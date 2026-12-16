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
- /reposicao → sugestões de reposição da filial do usuário vinculado
  (T-09/RF-07, cálculo em app/mensageria/reposicao.py); a lista numerada
  fica em cache em memória (chat_id → lista, com TTL) para a confirmação
  da T-10;
- /ajuda → lista de comandos e exemplos;
- comando desconhecido → sugere /ajuda;
- texto livre (chat vinculado, T-08/RF-05) → usa a MESMA função de
  orquestração do endpoint HTTP (app/assistente/orquestrador.perguntar:
  LLM → fallback → validar_sql → executar_sql) e responde com uma tabela
  HTML monoespaçada (limitada a 15 linhas e 3900 chars). Sem LLM e fora
  dos templates → mensagem amigável com a lista do fallback (RNF-01).

Toda resposta é formatada em HTML do Telegram (parse_mode já configurado
em app/mensageria/telegram.py) e enviada via `enviar_mensagem(chat_id=...)`.
Falha de envio degrada com log, sem quebrar o polling (constitution nº 7).
"""

from __future__ import annotations

import logging
import time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.assistente.orquestrador import PerguntaErro, perguntar
from app.mensageria import reposicao, telegram
from app.models import (
    Cliente,
    EstoqueFilial,
    Filial,
    ItemPedido,
    Pedido,
    Produto,
    Usuario,
    VinculoTelegram,
)

log = logging.getLogger("mensageria.copiloto")

LIMITE_ITENS_PEDIDO = 200
LIMITE_SUGESTOES = 30  # linhas de /reposicao por mensagem (limite do Telegram)

# Cache em memória das sugestões listadas por /reposicao (T-09), para a
# confirmação numerada da T-10: chat_id → (timestamp monotônico, lista de
# sugestões). Entradas expiram após TTL_CACHE_REPOSICAO segundos.
TTL_CACHE_REPOSICAO = 900  # 15 minutos
_CACHE_REPOSICAO: dict[str, tuple[float, list[dict]]] = {}


def guardar_sugestoes_cache(chat_id: str, sugestoes: list[dict]) -> None:
    """Guarda a lista numerada do /reposicao para a confirmação da T-10."""
    _CACHE_REPOSICAO[chat_id] = (time.monotonic(), sugestoes)


def obter_sugestoes_cache(chat_id: str) -> list[dict] | None:
    """Devolve a lista em cache do chat, ou None se inexistente/expirada."""
    entrada = _CACHE_REPOSICAO.get(chat_id)
    if entrada is None:
        return None
    timestamp, sugestoes = entrada
    if time.monotonic() - timestamp > TTL_CACHE_REPOSICAO:
        _CACHE_REPOSICAO.pop(chat_id, None)
        return None
    return sugestoes

# Limites da resposta da consulta livre (RF-05): o Telegram aceita ~4096
# caracteres por mensagem; deixamos folga e truncamos a tabela antes.
LIMITE_LINHAS_TABELA = 15
LIMITE_CHARS_TABELA = 3200
LIMITE_CHARS_RESPOSTA = 3900
LARGURA_MAX_CELULA = 30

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
        "📦 <code>/reposicao</code> — sugestões de reposição da sua filial\n"
        "   Ex.: <code>/reposicao</code>\n\n"
        "❓ <code>/ajuda</code> — mostra esta lista"
    )


def _responder_desconhecido(comando: str) -> str:
    return (
        f"🤷 Não conheço o comando <code>/{telegram.escapar_html(comando)}</code>.\n"
        "Envie <code>/ajuda</code> para ver o que posso responder."
    )


# --- reposição (RF-07, T-09) ----------------------------------------------------


def _rotulo_urgencia(urgencia: str) -> str:
    return "CRÍTICO" if urgencia == "critico" else "ATENÇÃO"


def _formatar_sugestao(indice: int, sugestao: dict) -> str:
    """Linha numerada de uma sugestão (HTML do Telegram)."""
    consumo = f"{sugestao['consumo_medio']:.1f}".replace(".", ",")
    linha = (
        f"{indice}. <b>{telegram.escapar_html(sugestao['sku'])}</b> — "
        f"{telegram.escapar_html(sugestao['produto'])} · "
        f"estoque {sugestao['estoque_atual']}/{sugestao['minimo']} · "
        f"consumo {consumo}/dia"
    )
    if sugestao["sugerido"] > 0:
        linha += f" · sugerido {sugestao['sugerido']}"
    else:
        linha += " · sem sugestão (estoque baixo)"
    linha += f" · <b>{_rotulo_urgencia(sugestao['urgencia'])}</b>"
    return linha


async def _responder_reposicao(db: AsyncSession, chat_id: str, vinculo: VinculoTelegram) -> str:
    """/reposicao: sugestões da filial do usuário vinculado (RF-07, somente SELECT)."""
    usuario = await db.get(Usuario, vinculo.usuario_id)
    if usuario is None or usuario.filial_id is None:
        return (
            "🏬 Seu usuário não está vinculado a uma filial no sistema.\n"
            "Peça a um administrador para definir a sua filial e tente novamente."
        )

    sugestoes = await reposicao.sugerir_reposicao(db, usuario.filial_id)
    if not sugestoes:
        return "✅ Nenhum produto abaixo do estoque mínimo na sua filial no momento."

    # guarda a lista numerada em cache (chat_id → lista) para a confirmação da T-10
    guardar_sugestoes_cache(chat_id, sugestoes)

    visiveis = sugestoes[:LIMITE_SUGESTOES]
    linhas = [_formatar_sugestao(i + 1, s) for i, s in enumerate(visiveis)]
    if len(sugestoes) > LIMITE_SUGESTOES:
        linhas.append(f"ℹ️ Mostrando {LIMITE_SUGESTOES} de {len(sugestoes)} produto(s).")
    partes = [
        "📦 <b>Sugestões de reposição</b>",
        *linhas,
        "",
        "Para confirmar uma reposição, responda: <code>confirmar reposição &lt;número&gt;</code>",
        "Ex.: <code>confirmar reposição 1</code>",
    ]
    return "\n".join(partes)


# --- consulta livre (RF-05, T-08) ----------------------------------------------


def _resumir(valor, largura: int = LARGURA_MAX_CELULA) -> str:
    """Texto da célula, resumido se estourar a largura."""
    texto = "" if valor is None else str(valor)
    return texto if len(texto) <= largura else texto[: largura - 1] + "…"


def _formatar_tabela(colunas: list[str], linhas: list[list]) -> str:
    """Tabela monoespaçada em HTML do Telegram, limitada em linhas e tamanho."""
    colunas_visiveis = [telegram.escapar_html(_resumir(c, 20)) for c in colunas]
    celulas = [
        [telegram.escapar_html(_resumir(v)) for v in linha]
        for linha in linhas[:LIMITE_LINHAS_TABELA]
    ]
    larguras = [
        max([len(colunas_visiveis[i])] + [len(l[i]) for l in celulas])
        for i in range(len(colunas_visiveis))
    ]

    def linha_formatada(valores: list[str]) -> str:
        return " | ".join(v.ljust(larguras[i]) for i, v in enumerate(valores))

    partes = [linha_formatada(colunas_visiveis)]
    if celulas:
        partes.append("-+-".join("-" * l for l in larguras))
        partes.extend(linha_formatada(l) for l in celulas)
    else:
        partes.append("(sem resultados)")
    tabela = "\n".join(partes)
    if len(tabela) > LIMITE_CHARS_TABELA:
        tabela = tabela[: LIMITE_CHARS_TABELA - 1] + "…"
    return tabela


def _responder_consulta(pergunta: str, colunas: list[str], linhas: list[list]) -> str:
    """Resposta HTML da consulta livre: cabeçalho + tabela + nota de truncagem."""
    partes = [
        f"🔎 <b>Resposta para:</b> {telegram.escapar_html(pergunta[:100])}",
        f"<pre>{_formatar_tabela(colunas, linhas)}</pre>",
    ]
    if len(linhas) > LIMITE_LINHAS_TABELA:
        partes.append(
            f"ℹ️ Mostrando {LIMITE_LINHAS_TABELA} de {len(linhas)} linha(s)."
        )
    resposta = "\n\n".join(partes)
    if len(resposta) > LIMITE_CHARS_RESPOSTA:
        resposta = resposta[: LIMITE_CHARS_RESPOSTA - len("</pre>")] + "</pre>"
    return resposta


def _responder_erro_consulta(erro: PerguntaErro) -> str:
    """Converte os erros tipados do orquestrador em mensagem amigável."""
    if erro.dica:
        # LLM indisponível e sem template (503/502): reaproveita a mensagem
        # existente do fallback com a lista do que responde sem LLM (RNF-01).
        return (
            "🤖 Não consegui responder essa pergunta agora.\n\n"
            f"{telegram.escapar_html(erro.dica)}\n\n"
            "Envie <code>/ajuda</code> para ver os comandos diretos que "
            "sempre funcionam."
        )
    if erro.status_code == 422:
        return (
            "🤖 A consulta gerada para essa pergunta foi bloqueada por "
            "segurança.\nTente reformular de outra forma, ou envie "
            "<code>/ajuda</code>."
        )
    return (
        "🤖 Deu erro ao executar a consulta.\nTente novamente em instantes, "
        "ou envie <code>/ajuda</code>."
    )


async def _responder_texto_livre(db: AsyncSession, vinculo: VinculoTelegram, texto: str) -> str:
    """Mensagem livre de chat vinculado: mesmo pipeline do endpoint HTTP (T-08)."""
    usuario = await db.get(Usuario, vinculo.usuario_id)
    try:
        _, colunas, linhas = await perguntar(db, texto, usuario=usuario)
    except PerguntaErro as erro:
        return _responder_erro_consulta(erro)
    return _responder_consulta(texto, colunas, linhas)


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
        resposta = await _responder_texto_livre(db, vinculo, mensagem.get("texto", ""))
    elif comando == "estoque":
        resposta = await _responder_estoque(db, argumentos)
    elif comando == "pedidos":
        resposta = await _responder_pedidos(db, argumentos)
    elif comando == "reposicao":
        resposta = await _responder_reposicao(db, chat_id, vinculo)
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
