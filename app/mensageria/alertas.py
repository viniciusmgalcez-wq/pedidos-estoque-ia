"""Disparo de alertas (não interrompe a operação de negócio se falhar)."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.mensageria import telegram
from app.models import ConfiguracaoEmpresa, Filial, ItemPedido, Pedido, Produto

log = logging.getLogger("mensageria.alertas")


async def _cfg_empresa(db: AsyncSession) -> ConfiguracaoEmpresa | None:
    return await db.get(ConfiguracaoEmpresa, 1)


async def talvez_alertar_estoque(
    db: AsyncSession,
    *,
    produto: Produto,
    estoque_antes: int,
    origem: str,
    estoque_atual: int | None = None,
    estoque_minimo: int | None = None,
    unidade: str | None = None,
    usuario_id: int | None = None,
) -> bool:
    """Envia Telegram se o produto acabou de entrar em alerta (antes ok → agora baixo)."""
    atual = produto.estoque_atual if estoque_atual is None else estoque_atual
    minimo = produto.estoque_minimo if estoque_minimo is None else estoque_minimo
    agora_alerta = atual <= minimo
    antes_alerta = estoque_antes <= minimo
    if not agora_alerta or antes_alerta:
        return False

    cfg = await _cfg_empresa(db)
    if cfg is not None and (not cfg.alertas_estoque or not cfg.telegram_alertas_estoque):
        return False
    if not telegram.telegram_configurado():
        return False

    texto = telegram.formatar_alerta_estoque(
        empresa=cfg.empresa_nome if cfg else "Pedidos & Estoque",
        unidade=unidade or (cfg.unidade_nome if cfg else "Matriz"),
        sku=produto.sku,
        nome=produto.nome,
        estoque_atual=atual,
        estoque_minimo=minimo,
        origem=origem,
    )
    try:
        await telegram.enviar_mensagem(texto)
    except telegram.TelegramErro as exc:
        log.warning("Falha ao enviar alerta Telegram: %s", exc)
        await auditoria.registrar(
            db,
            acao="telegram.alerta_falha",
            recurso="produtos",
            recurso_id=produto.id,
            detalhe=str(exc)[:200],
            sucesso=False,
            usuario_id=usuario_id,
        )
        return False

    await auditoria.registrar(
        db,
        acao="telegram.alerta_estoque",
        recurso="produtos",
        recurso_id=produto.id,
        detalhe=f"saldo={atual} min={minimo} origem={origem}",
        usuario_id=usuario_id,
    )
    return True


async def talvez_alertar_pedido(
    db: AsyncSession,
    *,
    pedido: Pedido,
    itens: list[ItemPedido],
    usuario_id: int | None = None,
) -> bool:
    """Resumo opcional de pedido confirmado no Telegram."""
    cfg = await _cfg_empresa(db)
    if cfg is None or not cfg.telegram_alertas_pedidos:
        return False
    if not telegram.telegram_configurado():
        return False

    filial = await db.get(Filial, pedido.filial_id) if pedido.filial_id else None
    unidade = filial.nome if filial else cfg.unidade_nome
    linhas = []
    for item in itens:
        produto = await db.get(Produto, item.produto_id)
        nome = produto.nome if produto else f"#{item.produto_id}"
        linhas.append(f"• {telegram.escapar_html(nome)} × {item.quantidade}")
    total_brl = f"{pedido.total_centavos / 100:.2f}".replace(".", ",")
    texto = (
        f"🧾 <b>Pedido confirmado #{pedido.id}</b>\n"
        f"<b>{telegram.escapar_html(cfg.empresa_nome)}</b> · {telegram.escapar_html(unidade)}\n\n"
        + "\n".join(linhas)
        + f"\n\nTotal: <b>R$ {total_brl}</b>"
    )
    try:
        await telegram.enviar_mensagem(texto)
    except telegram.TelegramErro as exc:
        log.warning("Falha ao enviar resumo de pedido: %s", exc)
        await auditoria.registrar(
            db,
            acao="telegram.pedido_falha",
            recurso="pedidos",
            recurso_id=pedido.id,
            detalhe=str(exc)[:200],
            sucesso=False,
            usuario_id=usuario_id,
        )
        return False

    await auditoria.registrar(
        db,
        acao="telegram.pedido",
        recurso="pedidos",
        recurso_id=pedido.id,
        detalhe=f"total={pedido.total_centavos}",
        usuario_id=usuario_id,
    )
    return True
