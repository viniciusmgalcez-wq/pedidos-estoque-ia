"""Helpers de filial (matriz padrão)."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ConfiguracaoEmpresa, Filial


async def garantir_matriz(db: AsyncSession) -> Filial:
    result = await db.execute(select(Filial).where(Filial.eh_matriz.is_(True)).limit(1))
    matriz = result.scalar_one_or_none()
    if matriz is not None:
        return matriz

    result = await db.execute(select(Filial).order_by(Filial.id).limit(1))
    qualquer = result.scalar_one_or_none()
    if qualquer is not None:
        qualquer.eh_matriz = True
        await db.commit()
        await db.refresh(qualquer)
        return qualquer

    cfg = await db.get(ConfiguracaoEmpresa, 1)
    matriz = Filial(
        codigo="MAT",
        nome=(cfg.unidade_nome if cfg and cfg.unidade_nome else "Matriz"),
        cidade="",
        uf="",
        endereco="",
        telefone="",
        email="",
        ativa=True,
        eh_matriz=True,
    )
    db.add(matriz)
    await db.commit()
    await db.refresh(matriz)
    return matriz


async def definir_matriz(db: AsyncSession, filial_id: int) -> None:
    await db.execute(update(Filial).values(eh_matriz=False))
    await db.execute(update(Filial).where(Filial.id == filial_id).values(eh_matriz=True))
