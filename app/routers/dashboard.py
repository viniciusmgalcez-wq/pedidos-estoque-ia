from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_usuario_atual
from app.database import get_db
from app.filiais_svc import garantir_matriz
from app.models import (
    Cliente,
    EstoqueFilial,
    Filial,
    ItemPedido,
    Pedido,
    Produto,
    StatusPedido,
    Usuario,
)
from app.schemas.dashboard import DashboardResumo, SeriePonto, SerieSaida

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


async def _filial_id(
    db: AsyncSession,
    filial_id: int | None,
    x_filial_id: int | None,
    usuario: Usuario,
) -> int:
    matriz = await garantir_matriz(db)
    escolhida = filial_id or x_filial_id or usuario.filial_id or matriz.id
    filial = await db.get(Filial, escolhida)
    if filial is None or not filial.ativa:
        return matriz.id
    return filial.id


@router.get("/resumo", response_model=DashboardResumo)
async def resumo(
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    fid = await _filial_id(db, filial_id, x_filial_id, usuario)

    async def escalar(stmt) -> int:
        return (await db.execute(stmt)).scalar_one()

    return DashboardResumo(
        total_produtos=await escalar(select(func.count()).select_from(Produto)),
        produtos_alerta=await escalar(
            select(func.count())
            .select_from(EstoqueFilial)
            .where(
                EstoqueFilial.filial_id == fid,
                EstoqueFilial.estoque_atual <= EstoqueFilial.estoque_minimo,
            )
        ),
        total_clientes=await escalar(select(func.count()).select_from(Cliente)),
        pedidos_confirmados=await escalar(
            select(func.count())
            .select_from(Pedido)
            .where(Pedido.status == StatusPedido.confirmado, Pedido.filial_id == fid)
        ),
        pedidos_rascunho=await escalar(
            select(func.count())
            .select_from(Pedido)
            .where(Pedido.status == StatusPedido.rascunho, Pedido.filial_id == fid)
        ),
        faturamento_centavos=await escalar(
            select(func.coalesce(func.sum(Pedido.total_centavos), 0))
            .select_from(Pedido)
            .where(Pedido.status == StatusPedido.confirmado, Pedido.filial_id == fid)
        ),
    )


@router.get("/series", response_model=list[SerieSaida])
async def series(
    tipo: str = Query(default="mais_vendidos", pattern="^(mais_vendidos|por_status|faturamento_por_pedido)$"),
    limite: int = Query(default=10, ge=1, le=50),
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    fid = await _filial_id(db, filial_id, x_filial_id, usuario)

    if tipo == "mais_vendidos":
        stmt = (
            select(
                Produto.nome,
                func.sum(ItemPedido.quantidade).label("qtd"),
                func.coalesce(EstoqueFilial.estoque_atual, 0),
            )
            .join(ItemPedido, ItemPedido.produto_id == Produto.id)
            .join(Pedido, Pedido.id == ItemPedido.pedido_id)
            .outerjoin(
                EstoqueFilial,
                (EstoqueFilial.produto_id == Produto.id) & (EstoqueFilial.filial_id == fid),
            )
            .where(Pedido.status == StatusPedido.confirmado, Pedido.filial_id == fid)
            .group_by(Produto.id, Produto.nome, EstoqueFilial.estoque_atual)
            .order_by(func.sum(ItemPedido.quantidade).desc())
            .limit(limite)
        )
        linhas = (await db.execute(stmt)).all()
        return [
            SerieSaida(
                tipo=tipo,
                pontos=[SeriePonto(label=nome, valor=qtd, extra=estoque) for nome, qtd, estoque in linhas],
            )
        ]

    if tipo == "por_status":
        stmt = (
            select(Pedido.status, func.count())
            .where(Pedido.filial_id == fid)
            .group_by(Pedido.status)
            .order_by(func.count().desc())
        )
        return [
            SerieSaida(
                tipo=tipo,
                pontos=[SeriePonto(label=s.value, valor=n) for s, n in (await db.execute(stmt)).all()],
            )
        ]

    stmt = (
        select(Pedido.id, Pedido.total_centavos)
        .where(Pedido.status == StatusPedido.confirmado, Pedido.filial_id == fid)
        .order_by(Pedido.confirmed_at.desc())
        .limit(limite)
    )
    return [
        SerieSaida(
            tipo=tipo,
            pontos=[SeriePonto(label=f"#{pid}", valor=total) for pid, total in (await db.execute(stmt)).all()],
        )
    ]
