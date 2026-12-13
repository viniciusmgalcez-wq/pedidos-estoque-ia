"""Estoque por filial — fonte de verdade operacional."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EstoqueFilial, Filial, Produto


async def obter_ou_criar_estoque(
    db: AsyncSession,
    *,
    produto_id: int,
    filial_id: int,
    estoque_atual: int = 0,
    estoque_minimo: int | None = None,
) -> EstoqueFilial:
    result = await db.execute(
        select(EstoqueFilial).where(
            EstoqueFilial.produto_id == produto_id,
            EstoqueFilial.filial_id == filial_id,
        )
    )
    row = result.scalar_one_or_none()
    if row is not None:
        return row

    if estoque_minimo is None:
        produto = await db.get(Produto, produto_id)
        estoque_minimo = produto.estoque_minimo if produto else 0

    row = EstoqueFilial(
        produto_id=produto_id,
        filial_id=filial_id,
        estoque_atual=estoque_atual,
        estoque_minimo=estoque_minimo,
    )
    db.add(row)
    await db.flush()
    return row


async def semear_filial_nova(db: AsyncSession, filial_id: int) -> int:
    """Cria saldo zero de todos os produtos na nova filial."""
    produtos = (await db.execute(select(Produto))).scalars().all()
    criados = 0
    for p in produtos:
        existe = await db.execute(
            select(EstoqueFilial.id).where(
                EstoqueFilial.produto_id == p.id,
                EstoqueFilial.filial_id == filial_id,
            )
        )
        if existe.scalar_one_or_none() is not None:
            continue
        db.add(
            EstoqueFilial(
                produto_id=p.id,
                filial_id=filial_id,
                estoque_atual=0,
                estoque_minimo=p.estoque_minimo,
            )
        )
        criados += 1
    await db.flush()
    return criados


async def semear_produto_nas_filiais(
    db: AsyncSession,
    *,
    produto_id: int,
    estoque_inicial: int,
    estoque_minimo: int,
    filial_inicial_id: int,
) -> None:
    """Novo produto: saldo inicial só na filial escolhida; demais com zero."""
    filiais = (await db.execute(select(Filial))).scalars().all()
    for f in filiais:
        qty = estoque_inicial if f.id == filial_inicial_id else 0
        db.add(
            EstoqueFilial(
                produto_id=produto_id,
                filial_id=f.id,
                estoque_atual=qty,
                estoque_minimo=estoque_minimo,
            )
        )
    await db.flush()


async def baixar_estoque_atomico(
    db: AsyncSession,
    *,
    produto_id: int,
    filial_id: int,
    quantidade: int,
) -> int | None:
    """UPDATE condicional. Devolve saldo após a baixa ou None se insuficiente."""
    await obter_ou_criar_estoque(db, produto_id=produto_id, filial_id=filial_id)
    stmt = (
        update(EstoqueFilial)
        .where(
            EstoqueFilial.produto_id == produto_id,
            EstoqueFilial.filial_id == filial_id,
            EstoqueFilial.estoque_atual >= quantidade,
        )
        .values(estoque_atual=EstoqueFilial.estoque_atual - quantidade)
        .returning(EstoqueFilial.estoque_atual)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def devolver_estoque(
    db: AsyncSession,
    *,
    produto_id: int,
    filial_id: int,
    quantidade: int,
) -> int:
    await obter_ou_criar_estoque(db, produto_id=produto_id, filial_id=filial_id)
    stmt = (
        update(EstoqueFilial)
        .where(
            EstoqueFilial.produto_id == produto_id,
            EstoqueFilial.filial_id == filial_id,
        )
        .values(estoque_atual=EstoqueFilial.estoque_atual + quantidade)
        .returning(EstoqueFilial.estoque_atual)
    )
    return (await db.execute(stmt)).scalar_one()


async def sincronizar_produto_agregado(db: AsyncSession, produto_id: int) -> None:
    """Mantém produtos.estoque_* como soma (útil para assistente/legado)."""
    total = (
        await db.execute(
            select(EstoqueFilial.estoque_atual).where(EstoqueFilial.produto_id == produto_id)
        )
    ).scalars().all()
    produto = await db.get(Produto, produto_id)
    if produto is None:
        return
    produto.estoque_atual = sum(total) if total else 0
