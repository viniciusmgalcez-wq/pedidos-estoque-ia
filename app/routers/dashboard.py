from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_usuario_atual
from app.database import get_db
from app.models import ItemPedido, Cliente, Pedido, Produto, StatusPedido, Usuario
from app.schemas.dashboard import DashboardResumo, SeriePonto, SerieSaida

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/resumo", response_model=DashboardResumo)
async def resumo(
    _: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    async def escalar(stmt) -> int:
        return (await db.execute(stmt)).scalar_one()

    return DashboardResumo(
        total_produtos=await escalar(select(func.count()).select_from(Produto)),
        produtos_alerta=await escalar(
            select(func.count()).select_from(Produto).where(Produto.estoque_atual <= Produto.estoque_minimo)
        ),
        total_clientes=await escalar(select(func.count()).select_from(Cliente)),
        pedidos_confirmados=await escalar(
            select(func.count()).select_from(Pedido).where(Pedido.status == StatusPedido.confirmado)
        ),
        pedidos_rascunho=await escalar(
            select(func.count()).select_from(Pedido).where(Pedido.status == StatusPedido.rascunho)
        ),
        faturamento_centavos=await escalar(
            select(func.coalesce(func.sum(Pedido.total_centavos), 0))
            .select_from(Pedido)
            .where(Pedido.status == StatusPedido.confirmado)
        ),
    )


@router.get("/series", response_model=list[SerieSaida])
async def series(
    tipo: str = Query(default="mais_vendidos", pattern="^(mais_vendidos|por_status|faturamento_por_pedido)$"),
    limite: int = Query(default=10, ge=1, le=50),
    _: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    if tipo == "mais_vendidos":
        # Quantidade vendida por produto, considerando pedidos confirmados.
        stmt = (
            select(Produto.nome, func.sum(ItemPedido.quantidade).label("qtd"), Produto.estoque_atual)
            .join(ItemPedido, ItemPedido.produto_id == Produto.id)
            .join(Pedido, Pedido.id == ItemPedido.pedido_id)
            .where(Pedido.status == StatusPedido.confirmado)
            .group_by(Produto.id, Produto.nome, Produto.estoque_atual)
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
            .group_by(Pedido.status)
            .order_by(func.count().desc())
        )
        return [
            SerieSaida(
                tipo=tipo,
                pontos=[SeriePonto(label=s.value, valor=n) for s, n in (await db.execute(stmt)).all()],
            )
        ]

    # faturamento_por_pedido: últimos pedidos confirmados
    stmt = (
        select(Pedido.id, Pedido.total_centavos)
        .where(Pedido.status == StatusPedido.confirmado)
        .order_by(Pedido.confirmed_at.desc())
        .limit(limite)
    )
    return [
        SerieSaida(
            tipo=tipo,
            pontos=[SeriePonto(label=f"#{pid}", valor=total) for pid, total in (await db.execute(stmt)).all()],
        )
    ]
