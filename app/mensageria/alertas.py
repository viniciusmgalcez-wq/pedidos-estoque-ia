"""Disparo de alertas (não interrompe a operação de negócio se falhar).

Endereçamento por vínculo (T-05): cada alerta vai ao chat Telegram do
vínculo ativo de cada destinatário — nada de chat global. Se ninguém tem
vínculo, nada é enviado (o chat legado foi migrado para o admin na T-03).
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.mensageria import telegram
from app.models import ConfiguracaoEmpresa, Filial, ItemPedido, Pedido, Perfil, Produto

log = logging.getLogger("mensageria.alertas")


async def _cfg_empresa(db: AsyncSession) -> ConfiguracaoEmpresa | None:
    return await db.get(ConfiguracaoEmpresa, 1)


async def _enviar_para_todos(
    db: AsyncSession,
    *,
    texto: str,
    destinatarios: list[int],
) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """Envia texto a cada destinatário. Falha de um não impede os demais.

    Retorna (sucessos, falhas) como pares (usuario_id, motivo).
    """
    sucessos: list[tuple[int, str]] = []
    falhas: list[tuple[int, str]] = []
    for usuario_destino in destinatarios:
        ok, motivo = await telegram.enviar_para_usuario(db, usuario_destino, texto)
        (sucessos if ok else falhas).append((usuario_destino, motivo))
    return sucessos, falhas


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
    filial_id: int | None = None,
) -> bool:
    """Envia Telegram se o produto acabou de entrar em alerta (antes ok → agora baixo).

    Destinatários (RF-03): todos os usuários ATIVOS com vínculo ativo, perfil
    estoquista OU admin, da MESMA filial do estoque que cruzou o limite.
    """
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

    # Flags de config continuam sendo o interruptor mestre; o endereçamento é por vínculo.
    destinatarios = await telegram.destinatarios_por_perfil(
        db, filial_id, (Perfil.estoquista, Perfil.admin)
    )
    if not destinatarios:
        log.info(
            "Alerta de estoque do produto %s sem destinatários com vínculo (filial=%s)",
            produto.id,
            filial_id,
        )
        return False

    sucessos, falhas = await _enviar_para_todos(db, texto=texto, destinatarios=destinatarios)
    for _usuario, motivo in falhas:
        log.warning("Falha ao enviar alerta de estoque: %s", motivo)
        await auditoria.registrar(
            db,
            acao="telegram.alerta_falha",
            recurso="produtos",
            recurso_id=produto.id,
            detalhe=motivo[:200],
            sucesso=False,
            usuario_id=usuario_id,
        )
    if not sucessos:
        return False

    await auditoria.registrar(
        db,
        acao="telegram.alerta_estoque",
        recurso="produtos",
        recurso_id=produto.id,
        detalhe=f"saldo={atual} min={minimo} origem={origem} destinos={len(sucessos)}",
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
    """Resumo opcional de pedido confirmado no Telegram (RF-04).

    Destinatários: o vendedor CRIADOR do pedido + admins da filial do pedido,
    todos via vínculo ativo. Sem vínculo, o destinatário é simplesmente pulado.
    """
    cfg = await _cfg_empresa(db)
    if cfg is None or not cfg.telegram_alertas_pedidos:
        return False
    if not telegram.telegram_configurado():
        return False

    filial = await db.get(Filial, pedido.filial_id) if pedido.filial_id else None
    if filial is None:
        matriz = (
            (await db.execute(select(Filial).where(Filial.eh_matriz.is_(True)).limit(1)))
            .scalar_one_or_none()
        )
        filial = matriz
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

    admins = await telegram.destinatarios_por_perfil(
        db, filial.id if filial else None, (Perfil.admin,)
    )
    destinos: list[int] = []
    for uid in (pedido.vendedor_id, *admins):
        if uid is not None and uid not in destinos:
            destinos.append(uid)
    if not destinos:
        log.info("Alerta do pedido %s sem destinatários com vínculo", pedido.id)
        return False

    sucessos, falhas = await _enviar_para_todos(db, texto=texto, destinatarios=destinos)
    for _usuario, motivo in falhas:
        log.warning("Falha ao enviar resumo de pedido: %s", motivo)
        await auditoria.registrar(
            db,
            acao="telegram.pedido_falha",
            recurso="pedidos",
            recurso_id=pedido.id,
            detalhe=motivo[:200],
            sucesso=False,
            usuario_id=usuario_id,
        )
    if not sucessos:
        return False

    await auditoria.registrar(
        db,
        acao="telegram.pedido",
        recurso="pedidos",
        recurso_id=pedido.id,
        detalhe=f"total={pedido.total_centavos} destinos={len(sucessos)}",
        usuario_id=usuario_id,
    )
    return True
