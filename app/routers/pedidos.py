from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import exige_perfil, get_usuario_atual
from app.database import get_db
from app.models import (
    Cliente,
    ItemPedido,
    MovimentacaoEstoque,
    Pedido,
    Perfil,
    Produto,
    StatusPedido,
    TipoMovimentacao,
    Usuario,
)
from app.schemas.pedido import PedidoEntrada, PedidoSaida

router = APIRouter(prefix="/pedidos", tags=["pedidos"])

_PEDIDO_ACESSO = Depends(exige_perfil(Perfil.admin, Perfil.vendedor))


@router.get("", response_model=list[PedidoSaida])
async def listar(
    usuario: Usuario = _PEDIDO_ACESSO,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Pedido).order_by(Pedido.created_at.desc(), Pedido.id.desc())
    if usuario.perfil == Perfil.vendedor:
        stmt = stmt.where(Pedido.vendedor_id == usuario.id)
    pedidos = (await db.execute(stmt)).unique().scalars().all()
    return pedidos


@router.post("", response_model=PedidoSaida, status_code=201)
async def criar_rascunho(
    dados: PedidoEntrada,
    usuario: Usuario = _PEDIDO_ACESSO,
    db: AsyncSession = Depends(get_db),
):
    if await db.get(Cliente, dados.cliente_id) is None:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    # Preço vem SEMPRE do banco, nunca do payload.
    pedido = Pedido(cliente_id=dados.cliente_id, vendedor_id=usuario.id)
    total = 0
    for item in dados.itens:
        produto = await db.get(Produto, item.produto_id)
        if produto is None or not produto.ativo:
            raise HTTPException(
                status_code=404,
                detail=f"Produto {item.produto_id} não encontrado ou inativo",
            )
        db.add(
            ItemPedido(
                pedido=pedido,
                produto=produto,
                quantidade=item.quantidade,
                preco_unitario_centavos=produto.preco_centavos,
            )
        )
        total += produto.preco_centavos * item.quantidade
    pedido.total_centavos = total
    db.add(pedido)
    await db.commit()
    await db.refresh(pedido)
    await db.refresh(pedido, attribute_names=["itens"])
    return pedido


@router.post("/{pedido_id}/confirmar", response_model=PedidoSaida)
async def confirmar(
    pedido_id: int,
    usuario: Usuario = _PEDIDO_ACESSO,
    db: AsyncSession = Depends(get_db),
):
    pedido = await db.get(Pedido, pedido_id)
    if pedido is None:
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    if pedido.status != StatusPedido.rascunho:
        raise HTTPException(
            status_code=409,
            detail=f"Pedido está '{pedido.status.value}', só rascunho pode ser confirmado",
        )

    itens = (await db.execute(select(ItemPedido).where(ItemPedido.pedido_id == pedido.id))).scalars().all()

    # Baixa atômica: cada UPDATE só passa se houver estoque suficiente.
    # Dois pedidos concorrentes no mesmo produto: um obtém rowcount=1, o outro 0 → rollback.
    try:
        for item in itens:
            stmt = (
                update(Produto)
                .where(Produto.id == item.produto_id, Produto.estoque_atual >= item.quantidade)
                .values(estoque_atual=Produto.estoque_atual - item.quantidade)
                .returning(Produto.estoque_atual)
            )
            saldo = (await db.execute(stmt)).scalar_one_or_none()
            if saldo is None:
                produto = await db.get(Produto, item.produto_id)
                nome = produto.nome if produto else f"#{item.produto_id}"
                raise HTTPException(
                    status_code=409,
                    detail=f"Estoque insuficiente para '{nome}': pedido de {item.quantidade} não pôde ser atendido",
                )
            db.add(
                MovimentacaoEstoque(
                    produto_id=item.produto_id,
                    tipo=TipoMovimentacao.saida,
                    quantidade=item.quantidade,
                    saldo_apos=saldo,
                    origem_tipo="pedido",
                    origem_id=pedido.id,
                    usuario_id=usuario.id,
                )
            )
        pedido.status = StatusPedido.confirmado
        pedido.confirmed_at = datetime.now(timezone.utc)
        await db.commit()
    except HTTPException:
        await db.rollback()
        raise
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Falha ao confirmar pedido")

    await db.refresh(pedido, attribute_names=["itens"])
    return pedido


@router.post("/{pedido_id}/cancelar", response_model=PedidoSaida)
async def cancelar(
    pedido_id: int,
    usuario: Usuario = _PEDIDO_ACESSO,
    db: AsyncSession = Depends(get_db),
):
    pedido = await db.get(Pedido, pedido_id)
    if pedido is None:
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    if pedido.status == StatusPedido.cancelado:
        raise HTTPException(status_code=409, detail="Pedido já está cancelado")

    if pedido.status == StatusPedido.confirmado:
        itens = (
            await db.execute(select(ItemPedido).where(ItemPedido.pedido_id == pedido.id))
        ).scalars().all()
        for item in itens:
            stmt = (
                update(Produto)
                .where(Produto.id == item.produto_id)
                .values(estoque_atual=Produto.estoque_atual + item.quantidade)
                .returning(Produto.estoque_atual)
            )
            saldo = (await db.execute(stmt)).scalar_one()
            db.add(
                MovimentacaoEstoque(
                    produto_id=item.produto_id,
                    tipo=TipoMovimentacao.entrada,
                    quantidade=item.quantidade,
                    saldo_apos=saldo,
                    origem_tipo="cancelamento_pedido",
                    origem_id=pedido.id,
                    usuario_id=usuario.id,
                )
            )

    pedido.status = StatusPedido.cancelado
    await db.commit()
    await db.refresh(pedido, attribute_names=["itens"])
    return pedido
