from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app import estoque_svc
from app.auth import exige_perfil
from app.database import get_db
from app.filiais_svc import garantir_matriz
from app.models import (
    Cliente,
    Filial,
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
from app.security import cliente_ip

router = APIRouter(prefix="/pedidos", tags=["pedidos"])

_PEDIDO_ACESSO = Depends(exige_perfil(Perfil.admin, Perfil.vendedor))


def _garantir_dono(pedido: Pedido, usuario: Usuario) -> None:
    """Vendedor só age nos próprios pedidos (anti-IDOR). Admin vê todos."""
    if usuario.perfil == Perfil.vendedor and pedido.vendedor_id != usuario.id:
        raise HTTPException(status_code=404, detail="Pedido não encontrado")


async def _resolver_filial(
    db: AsyncSession,
    filial_id: int | None,
    x_filial_id: int | None,
    usuario: Usuario,
) -> Filial:
    matriz = await garantir_matriz(db)
    escolhida = filial_id or x_filial_id or usuario.filial_id or matriz.id
    filial = await db.get(Filial, escolhida)
    if filial is None or not filial.ativa:
        raise HTTPException(status_code=404, detail="Filial não encontrada ou inativa")
    return filial


@router.get("", response_model=list[PedidoSaida])
async def listar(
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = _PEDIDO_ACESSO,
    db: AsyncSession = Depends(get_db),
):
    filial = await _resolver_filial(db, filial_id, x_filial_id, usuario)
    stmt = (
        select(Pedido)
        .where(Pedido.filial_id == filial.id)
        .order_by(Pedido.created_at.desc(), Pedido.id.desc())
    )
    if usuario.perfil == Perfil.vendedor:
        stmt = stmt.where(Pedido.vendedor_id == usuario.id)
    return (await db.execute(stmt)).unique().scalars().all()


@router.post("", response_model=PedidoSaida, status_code=201)
async def criar_rascunho(
    dados: PedidoEntrada,
    request: Request,
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = _PEDIDO_ACESSO,
    db: AsyncSession = Depends(get_db),
):
    if await db.get(Cliente, dados.cliente_id) is None:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    filial = await _resolver_filial(db, dados.filial_id, x_filial_id, usuario)

    # Preço vem SEMPRE do banco, nunca do payload.
    pedido = Pedido(cliente_id=dados.cliente_id, vendedor_id=usuario.id, filial_id=filial.id)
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
    await auditoria.registrar(
        db,
        acao="pedido.criar",
        recurso="pedidos",
        recurso_id=pedido.id,
        detalhe=f"itens={len(dados.itens)} total={pedido.total_centavos} filial={filial.codigo}",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return pedido


@router.post("/{pedido_id}/confirmar", response_model=PedidoSaida)
async def confirmar(
    pedido_id: int,
    request: Request,
    usuario: Usuario = _PEDIDO_ACESSO,
    db: AsyncSession = Depends(get_db),
):
    pedido = await db.get(Pedido, pedido_id)
    if pedido is None:
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    _garantir_dono(pedido, usuario)
    if pedido.status != StatusPedido.rascunho:
        raise HTTPException(
            status_code=409,
            detail=f"Pedido está '{pedido.status.value}', só rascunho pode ser confirmado",
        )

    matriz = await garantir_matriz(db)
    filial_id = pedido.filial_id or matriz.id
    filial = await db.get(Filial, filial_id)
    if filial is None or not filial.ativa:
        raise HTTPException(status_code=409, detail="Filial do pedido inválida ou inativa")

    itens = (await db.execute(select(ItemPedido).where(ItemPedido.pedido_id == pedido.id))).scalars().all()
    estoque_antes: dict[int, tuple[int, int]] = {}  # produto_id -> (atual, minimo)

    # Baixa atômica por filial: UPDATE condicional em estoques_filial.
    try:
        for item in itens:
            estoque = await estoque_svc.obter_ou_criar_estoque(
                db, produto_id=item.produto_id, filial_id=filial_id
            )
            estoque_antes[item.produto_id] = (estoque.estoque_atual, estoque.estoque_minimo)
            saldo = await estoque_svc.baixar_estoque_atomico(
                db,
                produto_id=item.produto_id,
                filial_id=filial_id,
                quantidade=item.quantidade,
            )
            if saldo is None:
                produto = await db.get(Produto, item.produto_id)
                nome = produto.nome if produto else f"#{item.produto_id}"
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Estoque insuficiente na filial {filial.codigo} para '{nome}': "
                        f"pedido de {item.quantidade} não pôde ser atendido"
                    ),
                )
            db.add(
                MovimentacaoEstoque(
                    produto_id=item.produto_id,
                    filial_id=filial_id,
                    tipo=TipoMovimentacao.saida,
                    quantidade=item.quantidade,
                    saldo_apos=saldo,
                    origem_tipo="pedido",
                    origem_id=pedido.id,
                    usuario_id=usuario.id,
                )
            )
            await estoque_svc.sincronizar_produto_agregado(db, item.produto_id)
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
    await auditoria.registrar(
        db,
        acao="pedido.confirmar",
        recurso="pedidos",
        recurso_id=pedido.id,
        detalhe=f"baixa_estoque filial={filial.codigo}",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )

    from app.mensageria.alertas import talvez_alertar_estoque, talvez_alertar_pedido

    for item in itens:
        produto = await db.get(Produto, item.produto_id)
        if produto is None:
            continue
        antes, minimo = estoque_antes.get(item.produto_id, (0, produto.estoque_minimo))
        estoque = await estoque_svc.obter_ou_criar_estoque(
            db, produto_id=item.produto_id, filial_id=filial_id
        )
        await talvez_alertar_estoque(
            db,
            produto=produto,
            estoque_atual=estoque.estoque_atual,
            estoque_minimo=estoque.estoque_minimo or minimo,
            estoque_antes=antes,
            origem=f"confirmação do pedido #{pedido.id}",
            unidade=filial.nome,
            usuario_id=usuario.id,
            filial_id=filial_id,
        )
    await talvez_alertar_pedido(
        db,
        pedido=pedido,
        itens=itens,
        usuario_id=usuario.id,
    )
    return pedido


@router.post("/{pedido_id}/cancelar", response_model=PedidoSaida)
async def cancelar(
    pedido_id: int,
    request: Request,
    usuario: Usuario = _PEDIDO_ACESSO,
    db: AsyncSession = Depends(get_db),
):
    pedido = await db.get(Pedido, pedido_id)
    if pedido is None:
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    _garantir_dono(pedido, usuario)
    if pedido.status == StatusPedido.cancelado:
        raise HTTPException(status_code=409, detail="Pedido já está cancelado")

    if pedido.status == StatusPedido.confirmado:
        matriz = await garantir_matriz(db)
        filial_id = pedido.filial_id or matriz.id
        itens = (
            await db.execute(select(ItemPedido).where(ItemPedido.pedido_id == pedido.id))
        ).scalars().all()
        for item in itens:
            saldo = await estoque_svc.devolver_estoque(
                db,
                produto_id=item.produto_id,
                filial_id=filial_id,
                quantidade=item.quantidade,
            )
            db.add(
                MovimentacaoEstoque(
                    produto_id=item.produto_id,
                    filial_id=filial_id,
                    tipo=TipoMovimentacao.entrada,
                    quantidade=item.quantidade,
                    saldo_apos=saldo,
                    origem_tipo="cancelamento_pedido",
                    origem_id=pedido.id,
                    usuario_id=usuario.id,
                )
            )
            await estoque_svc.sincronizar_produto_agregado(db, item.produto_id)

    pedido.status = StatusPedido.cancelado
    await db.commit()
    await db.refresh(pedido, attribute_names=["itens"])
    await auditoria.registrar(
        db,
        acao="pedido.cancelar",
        recurso="pedidos",
        recurso_id=pedido.id,
        detalhe="status_anterior",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return pedido
