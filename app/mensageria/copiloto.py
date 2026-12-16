"""Handler determinístico do copiloto Telegram — T-07 (RF-02, RF-06).

Implementa a interface `handler(mensagem, chat_id, db)` criada pela T-06
(app/mensageria/polling.py). Registrado no lifespan de app/main.py via
`polling.definir_handler(copiloto.handler)`.

Regras:
- Chat NÃO vinculado (sem VinculoTelegram ativo) → resposta amigável
  orientando procurar um admin, NENHUM efeito no sistema e auditoria
  `copiloto.chat_desconhecido` com chat mascarado (RF-02);
- /estoque <sku> → dados reais do produto em TODAS as filiais ativas
  (nome, filial, estoque, mínimo, status de alerta) — o chat não tem
  contexto de filial, então responde por todas;
- /pedidos <n> → número, cliente, status, total e itens (limitado a 200
  linhas, apenas SELECT);
- /ajuda → lista de comandos e exemplos;
- comando desconhecido → sugere /ajuda;
- texto livre → resposta determinística sugerindo /ajuda (sem LLM nesta
  task — RNF-01; linguagem natural entra na T-08).

Toda resposta é formatada em HTML do Telegram (parse_mode já configurado
em app/mensageria/telegram.py) e enviada via `enviar_mensagem(chat_id=...)`.
Falha de envio degrada com log, sem quebrar o polling (constitution nº 7).
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.mensageria import telegram
from app.models import (
    Cliente,
    EstoqueFilial,
    Filial,
    ItemPedido,
    Pedido,
    Produto,
    VinculoTelegram,
)

log = logging.getLogger("mensageria.copiloto")

LIMITE_ITENS_PEDIDO = 200

MSG_CHAT_DESCONHECIDO = (
    "🤖 Olá! Este chat ainda não está vinculado a uma conta do "
    "Pedidos &amp; Estoque IA.\n\n"
    "Por segurança, não executou nenhuma consulta.\n"
    "Por favor, procure um administrador do sistema para vincular "
    "este chat ao seu usuário."
)


# --- formatação ---------------------------------------------------------------


def _brl(centavos: int) -> str:
    """Formata centavos como valor em reais (pt-BR)."""
    return f"R$ {centavos / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _status_alerta(estoque: int, minimo: int) -> str:
    """Mesmo critério dos alertas (app/mensageria/alertas.py: atual <= mínimo)."""
    if estoque <= 0:
        return "🔴 crítico (zerado)"
    if estoque <= minimo:
        return "🟡 abaixo do mínimo"
    return "🟢 ok"


# --- consultas (somente SELECT) ------------------------------------------------


async def _vinculo_ativo(db: AsyncSession, chat_id: str) -> VinculoTelegram | None:
    return await db.scalar(
        select(VinculoTelegram).where(
            VinculoTelegram.chat_id == chat_id.strip(),
            VinculoTelegram.ativo.is_(True),
        )
    )


async def _responder_estoque(db: AsyncSession, argumentos: str) -> str:
    """/estoque <sku>: responde por todas as filiais ativas onde o produto existe."""
    sku = argumentos.split(None, 1)[0].strip() if argumentos.strip() else ""
    if not sku:
        return (
            "📦 Informe o SKU do produto.\n"
            "Exemplo: <code>/estoque MOT-0450</code>"
        )

    produto = await db.scalar(select(Produto).where(func.upper(Produto.sku) == sku.upper()))
    if produto is None:
        return (
            f"🤷 Não encontrei um produto com o SKU <code>{telegram.escapar_html(sku)}</code>.\n"
            "Confira o código e tente novamente."
        )

    linhas = (
        await db.execute(
            select(EstoqueFilial, Filial)
            .join(Filial, Filial.id == EstoqueFilial.filial_id)
            .where(EstoqueFilial.produto_id == produto.id, Filial.ativa.is_(True))
            .order_by(Filial.nome)
        )
    ).all()

    partes = [
        f"📦 <b>{telegram.escapar_html(produto.nome)}</b> — SKU "
        f"<code>{telegram.escapar_html(produto.sku)}</code>\n"
    ]
    if not linhas:
        partes.append(
            "Nenhuma filial ativa possui estoque registrado para este produto."
        )
    for estoque, filial in linhas:
        partes.append(
            f"• <b>{telegram.escapar_html(filial.nome)}</b>: {estoque.estoque_atual} un. "
            f"(mínimo {estoque.estoque_minimo}) — {_status_alerta(estoque.estoque_atual, estoque.estoque_minimo)}"
        )
    return "\n".join(partes)


async def _responder_pedidos(db: AsyncSession, argumentos: str) -> str:
    """/pedidos <n>: dados do pedido com itens (SELECT, limite de 200 linhas)."""
    bruto = argumentos.split(None, 1)[0].strip() if argumentos.strip() else ""
    if not bruto:
        return (
            "🧾 Informe o número do pedido.\n"
            "Exemplo: <code>/pedidos 42</code>"
        )
    if not bruto.isdigit():
        return (
            f"🤷 O número do pedido deve ser um número inteiro "
            f"(recebi <code>{telegram.escapar_html(bruto)}</code>).\n"
            "Exemplo: <code>/pedidos 42</code>"
        )

    pedido = await db.get(Pedido, int(bruto))  # SELECT por chave primária
    if pedido is None:
        return (
            f"🤷 Não encontrei o pedido <b>{telegram.escapar_html(bruto)}</b>.\n"
            "Confira o número e tente novamente."
        )

    cliente = await db.get(Cliente, pedido.cliente_id)
    itens = (
        await db.execute(
            select(ItemPedido, Produto)
            .join(Produto, Produto.id == ItemPedido.produto_id)
            .where(ItemPedido.pedido_id == pedido.id)
            .limit(LIMITE_ITENS_PEDIDO)
        )
    ).all()

    partes = [
        f"🧾 <b>Pedido #{pedido.id}</b>\n"
        f"Cliente: <b>{telegram.escapar_html(cliente.nome if cliente else "?")}</b>\n"
        f"Status: <b>{telegram.escapar_html(str(pedido.status.value))}</b>\n"
        f"Total: <b>{_brl(pedido.total_centavos)}</b>\n"
        f"<b>Itens ({len(itens)})</b>:"
    ]
    for item, produto in itens:
        partes.append(
            f"• {item.quantidade}x {telegram.escapar_html(produto.nome)} "
            f"({telegram.escapar_html(produto.sku)}) — {_brl(item.preco_unitario_centavos)} un."
        )
    return "\n".join(partes)


def _responder_ajuda() -> str:
    return (
        "🤖 <b>Copiloto — comandos disponíveis</b>\n\n"
        "📦 <code>/estoque &lt;sku&gt;</code> — estoque do produto em todas as filiais\n"
        "   Ex.: <code>/estoque MOT-0450</code>\n\n"
        "🧾 <code>/pedidos &lt;número&gt;</code> — dados e itens de um pedido\n"
        "   Ex.: <code>/pedidos 42</code>\n\n"
        "❓ <code>/ajuda</code> — mostra esta lista"
    )


def _responder_desconhecido(comando: str) -> str:
    return (
        f"🤷 Não conheço o comando <code>/{telegram.escapar_html(comando)}</code>.\n"
        "Envie <code>/ajuda</code> para ver o que posso responder."
    )


def _responder_texto_livre() -> str:
    return (
        "🤖 Por enquanto respondo apenas comandos diretos (sem consulta em "
        "linguagem natural).\n"
        "Envie <code>/ajuda</code> para ver os comandos disponíveis."
    )


# --- handler -------------------------------------------------------------------


async def handler(mensagem: dict, chat_id: str, db: AsyncSession) -> None:
    """Handler registrado via polling.definir_handler() — assinatura da T-06."""
    tipo = mensagem.get("tipo", "livre")
    comando = mensagem.get("comando", "")
    argumentos = mensagem.get("argumentos", "")

    vinculo = await _vinculo_ativo(db, chat_id)
    if vinculo is None:
        # RF-02: recusa amigável, nenhum efeito, auditoria com chat mascarado.
        await _enviar(MSG_CHAT_DESCONHECIDO, chat_id)
        await auditoria.registrar(
            db,
            acao="copiloto.chat_desconhecido",
            recurso="vinculos_telegram",
            detalhe=(
                f"chat={telegram.mascarar_chat(chat_id)} tipo={tipo} "
                f"comando={comando or '-'}"
            ),
        )
        return

    # Constitution nº 5: todo comando de chat gera evento de auditoria,
    # com chat mascarado (constitution nº 6).
    await auditoria.registrar(
        db,
        acao="copiloto.comando",
        recurso="copiloto",
        recurso_id=vinculo.id,
        usuario_id=vinculo.usuario_id,
        detalhe=(
            f"chat={telegram.mascarar_chat(chat_id)} comando={comando or '-'} "
            f"argumentos={argumentos[:100]}"
        ),
    )

    if tipo != "comando":
        resposta = _responder_texto_livre()
    elif comando == "estoque":
        resposta = await _responder_estoque(db, argumentos)
    elif comando == "pedidos":
        resposta = await _responder_pedidos(db, argumentos)
    elif comando == "ajuda":
        resposta = _responder_ajuda()
    else:
        resposta = _responder_desconhecido(comando)

    await _enviar(resposta, chat_id)


async def _enviar(texto: str, chat_id: str) -> None:
    """Envia a resposta; falha degrada com log (constitution nº 7)."""
    try:
        await telegram.enviar_mensagem(texto, chat_id=chat_id)
    except telegram.TelegramErro as exc:
        log.warning(
            "falha ao enviar resposta do copiloto: chat=%s: %s",
            telegram.mascarar_chat(chat_id),
            exc,
        )
