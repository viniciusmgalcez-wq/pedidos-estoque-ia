from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.auth import exige_perfil, get_usuario_atual
from app.database import get_db
from app.models import MovimentacaoEstoque, Perfil, Produto, TipoMovimentacao, Usuario
from app.schemas.dashboard import MovimentacaoSaida
from app.schemas.produto import MovimentacaoEntrada, ProdutoAtualizacao, ProdutoEntrada, ProdutoSaida
from app.security import cliente_ip

router = APIRouter(prefix="/produtos", tags=["produtos"])


def _to_saida(p: Produto) -> ProdutoSaida:
    return ProdutoSaida(
        id=p.id,
        sku=p.sku,
        nome=p.nome,
        preco_centavos=p.preco_centavos,
        estoque_atual=p.estoque_atual,
        estoque_minimo=p.estoque_minimo,
        ativo=p.ativo,
        alerta_estoque=p.estoque_atual <= p.estoque_minimo,
    )


@router.get("", response_model=list[ProdutoSaida])
async def listar(
    alerta: bool | None = None,
    _: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Produto).order_by(Produto.nome)
    if alerta:
        stmt = stmt.where(Produto.estoque_atual <= Produto.estoque_minimo)
    produtos = (await db.execute(stmt)).scalars().all()
    return [_to_saida(p) for p in produtos]


@router.post("", response_model=ProdutoSaida, status_code=201)
async def criar(
    dados: ProdutoEntrada,
    _: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
):
    existe = await db.execute(select(Produto).where(Produto.sku == dados.sku))
    if existe.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=f"SKU '{dados.sku}' já existe")
    produto = Produto(**dados.model_dump())
    db.add(produto)
    await db.flush()
    if dados.estoque_atual > 0:
        db.add(
            MovimentacaoEstoque(
                produto_id=produto.id,
                tipo=TipoMovimentacao.entrada,
                quantidade=dados.estoque_atual,
                saldo_apos=dados.estoque_atual,
                origem_tipo="criacao_produto",
                usuario_id=_.id,
            )
        )
    await db.commit()
    await db.refresh(produto)
    return _to_saida(produto)


@router.patch("/{produto_id}", response_model=ProdutoSaida)
async def atualizar(
    produto_id: int,
    dados: ProdutoAtualizacao,
    _: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
):
    produto = await db.get(Produto, produto_id)
    if produto is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    mudancas = dados.model_dump(exclude_unset=True)
    if "sku" in mudancas and mudancas["sku"] != produto.sku:
        conflito = await db.execute(select(Produto).where(Produto.sku == mudancas["sku"]))
        if conflito.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail=f"SKU '{mudancas['sku']}' já existe")
    for campo, valor in mudancas.items():
        setattr(produto, campo, valor)
    await db.commit()
    await db.refresh(produto)
    return _to_saida(produto)


@router.post("/{produto_id}/movimentar", response_model=ProdutoSaida)
async def movimentar(
    produto_id: int,
    dados: MovimentacaoEntrada,
    request: Request,
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
):
    if dados.tipo not in (t.value for t in TipoMovimentacao):
        raise HTTPException(status_code=422, detail="tipo deve ser entrada | saida | ajuste")
    if dados.tipo != "ajuste" and dados.quantidade <= 0:
        raise HTTPException(status_code=422, detail="quantidade deve ser positiva")
    produto = await db.get(Produto, produto_id)
    if produto is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado")

    estoque_antes = produto.estoque_atual
    if dados.tipo == "entrada":
        produto.estoque_atual += dados.quantidade
    elif dados.tipo == "saida":
        if produto.estoque_atual < dados.quantidade:
            raise HTTPException(
                status_code=409,
                detail=f"Estoque insuficiente: {produto.estoque_atual} disponível, {dados.quantidade} solicitado",
            )
        produto.estoque_atual -= dados.quantidade
    else:  # ajuste: quantidade absoluta
        produto.estoque_atual = dados.quantidade

    db.add(
        MovimentacaoEstoque(
            produto_id=produto.id,
            tipo=TipoMovimentacao(dados.tipo),
            quantidade=dados.quantidade,
            saldo_apos=produto.estoque_atual,
            origem_tipo=dados.origem_tipo,
            usuario_id=usuario.id,
        )
    )
    await db.commit()
    await db.refresh(produto)
    await auditoria.registrar(
        db,
        acao="estoque.movimentar",
        recurso="produtos",
        recurso_id=produto.id,
        detalhe=f"{dados.tipo}:{dados.quantidade}",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    from app.mensageria.alertas import talvez_alertar_estoque

    await talvez_alertar_estoque(
        db,
        produto=produto,
        estoque_antes=estoque_antes,
        origem=f"movimentação {dados.tipo}",
        usuario_id=usuario.id,
    )
    return _to_saida(produto)


@router.get("/{produto_id}/movimentacoes", response_model=list[MovimentacaoSaida])
async def movimentacoes(
    produto_id: int,
    _: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    if await db.get(Produto, produto_id) is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    stmt = (
        select(MovimentacaoEstoque)
        .where(MovimentacaoEstoque.produto_id == produto_id)
        .order_by(MovimentacaoEstoque.created_at.desc(), MovimentacaoEstoque.id.desc())
    )
    return (await db.execute(stmt)).scalars().all()
