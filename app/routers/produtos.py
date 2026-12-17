from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app import estoque_svc
from app import imagem_produto_svc
from app.auth import exige_perfil, get_usuario_atual
from app.database import get_db
from app.filiais_svc import garantir_matriz
from app.models import EstoqueFilial, Filial, MovimentacaoEstoque, Perfil, Produto, TipoMovimentacao, Usuario
from app.schemas.dashboard import MovimentacaoSaida
from app.schemas.produto import (
    GerarImagemEntrada,
    GerarImagemSaida,
    MovimentacaoEntrada,
    ProdutoAtualizacao,
    ProdutoEntrada,
    ProdutoSaida,
)
from app.security import cliente_ip

router = APIRouter(prefix="/produtos", tags=["produtos"])


async def _filial_contexto(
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


def _to_saida(p: Produto, estoque: EstoqueFilial) -> ProdutoSaida:
    return ProdutoSaida(
        id=p.id,
        sku=p.sku,
        nome=p.nome,
        preco_centavos=p.preco_centavos,
        estoque_atual=estoque.estoque_atual,
        estoque_minimo=estoque.estoque_minimo,
        imagem_url=p.imagem_url,
        ativo=p.ativo,
        alerta_estoque=estoque.estoque_atual <= estoque.estoque_minimo,
        filial_id=estoque.filial_id,
    )


@router.get("", response_model=list[ProdutoSaida])
async def listar(
    alerta: bool | None = None,
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    filial = await _filial_contexto(db, filial_id, x_filial_id, usuario)
    produtos = (await db.execute(select(Produto).order_by(Produto.nome))).scalars().all()
    saida: list[ProdutoSaida] = []
    for p in produtos:
        estoque = await estoque_svc.obter_ou_criar_estoque(
            db,
            produto_id=p.id,
            filial_id=filial.id,
            estoque_minimo=p.estoque_minimo,
        )
        item = _to_saida(p, estoque)
        if alerta and not item.alerta_estoque:
            continue
        saida.append(item)
    await db.commit()  # persiste linhas criadas sob demanda
    return saida


@router.post("/gerar-imagem", response_model=GerarImagemSaida)
async def gerar_imagem(
    dados: GerarImagemEntrada,
    request: Request,
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
):
    resultado = await imagem_produto_svc.gerar_imagem_produto(
        dados.nome,
        sku=dados.sku,
        descricao=dados.descricao,
    )
    await auditoria.registrar(
        db,
        acao="produto.gerar_imagem",
        recurso="produtos",
        detalhe=f"sku={dados.sku or '-'} fonte={resultado.fonte} modelo={resultado.modelo}"[:200],
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return GerarImagemSaida(
        imagem_url=resultado.imagem_url,
        modelo=resultado.modelo,
        fonte=resultado.fonte,
    )


@router.post("", response_model=ProdutoSaida, status_code=201)
async def criar(
    dados: ProdutoEntrada,
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
):
    filial = await _filial_contexto(db, dados.filial_id or filial_id, x_filial_id, usuario)
    existe = await db.execute(select(Produto).where(Produto.sku == dados.sku))
    if existe.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=f"SKU '{dados.sku}' já existe")

    payload = dados.model_dump(exclude={"filial_id"})
    produto = Produto(**payload)
    db.add(produto)
    await db.flush()
    await estoque_svc.semear_produto_nas_filiais(
        db,
        produto_id=produto.id,
        estoque_inicial=dados.estoque_atual,
        estoque_minimo=dados.estoque_minimo,
        filial_inicial_id=filial.id,
    )
    if dados.estoque_atual > 0:
        db.add(
            MovimentacaoEstoque(
                produto_id=produto.id,
                filial_id=filial.id,
                tipo=TipoMovimentacao.entrada,
                quantidade=dados.estoque_atual,
                saldo_apos=dados.estoque_atual,
                origem_tipo="criacao_produto",
                usuario_id=usuario.id,
            )
        )
    await estoque_svc.sincronizar_produto_agregado(db, produto.id)
    await db.commit()
    await db.refresh(produto)
    estoque = await estoque_svc.obter_ou_criar_estoque(db, produto_id=produto.id, filial_id=filial.id)
    return _to_saida(produto, estoque)


@router.patch("/{produto_id}", response_model=ProdutoSaida)
async def atualizar(
    produto_id: int,
    dados: ProdutoAtualizacao,
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
):
    filial = await _filial_contexto(db, filial_id, x_filial_id, usuario)
    produto = await db.get(Produto, produto_id)
    if produto is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    mudancas = dados.model_dump(exclude_unset=True)
    minimo_filial = mudancas.pop("estoque_minimo", None)
    if "sku" in mudancas and mudancas["sku"] != produto.sku:
        conflito = await db.execute(select(Produto).where(Produto.sku == mudancas["sku"]))
        if conflito.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail=f"SKU '{mudancas['sku']}' já existe")
    for campo, valor in mudancas.items():
        setattr(produto, campo, valor)
    if minimo_filial is not None:
        produto.estoque_minimo = minimo_filial  # default do catálogo
        estoque = await estoque_svc.obter_ou_criar_estoque(db, produto_id=produto.id, filial_id=filial.id)
        estoque.estoque_minimo = minimo_filial
    await db.commit()
    await db.refresh(produto)
    estoque = await estoque_svc.obter_ou_criar_estoque(db, produto_id=produto.id, filial_id=filial.id)
    return _to_saida(produto, estoque)


@router.post("/{produto_id}/movimentar", response_model=ProdutoSaida)
async def movimentar(
    produto_id: int,
    dados: MovimentacaoEntrada,
    request: Request,
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
):
    if dados.tipo not in (t.value for t in TipoMovimentacao):
        raise HTTPException(status_code=422, detail="tipo deve ser entrada | saida | ajuste")
    if dados.tipo != "ajuste" and dados.quantidade <= 0:
        raise HTTPException(status_code=422, detail="quantidade deve ser positiva")

    filial = await _filial_contexto(db, dados.filial_id or filial_id, x_filial_id, usuario)
    produto = await db.get(Produto, produto_id)
    if produto is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado")

    estoque = await estoque_svc.obter_ou_criar_estoque(db, produto_id=produto.id, filial_id=filial.id)
    estoque_antes = estoque.estoque_atual

    if dados.tipo == "entrada":
        estoque.estoque_atual += dados.quantidade
    elif dados.tipo == "saida":
        if estoque.estoque_atual < dados.quantidade:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Estoque insuficiente na filial {filial.codigo}: "
                    f"{estoque.estoque_atual} disponível, {dados.quantidade} solicitado"
                ),
            )
        estoque.estoque_atual -= dados.quantidade
    else:
        estoque.estoque_atual = dados.quantidade

    db.add(
        MovimentacaoEstoque(
            produto_id=produto.id,
            filial_id=filial.id,
            tipo=TipoMovimentacao(dados.tipo),
            quantidade=dados.quantidade,
            saldo_apos=estoque.estoque_atual,
            origem_tipo=dados.origem_tipo,
            usuario_id=usuario.id,
        )
    )
    await estoque_svc.sincronizar_produto_agregado(db, produto.id)
    await db.commit()
    await db.refresh(produto)
    await db.refresh(estoque)
    await auditoria.registrar(
        db,
        acao="estoque.movimentar",
        recurso="produtos",
        recurso_id=produto.id,
        detalhe=f"{dados.tipo}:{dados.quantidade}:filial={filial.codigo}",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    from app.mensageria.alertas import talvez_alertar_estoque

    await talvez_alertar_estoque(
        db,
        produto=produto,
        estoque_atual=estoque.estoque_atual,
        estoque_minimo=estoque.estoque_minimo,
        estoque_antes=estoque_antes,
        origem=f"movimentação {dados.tipo} · {filial.nome}",
        unidade=filial.nome,
        usuario_id=usuario.id,
        filial_id=filial.id,
    )
    return _to_saida(produto, estoque)


@router.get("/{produto_id}/movimentacoes", response_model=list[MovimentacaoSaida])
async def movimentacoes(
    produto_id: int,
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    if await db.get(Produto, produto_id) is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    filial = await _filial_contexto(db, filial_id, x_filial_id, usuario)
    stmt = (
        select(MovimentacaoEstoque)
        .where(
            MovimentacaoEstoque.produto_id == produto_id,
            MovimentacaoEstoque.filial_id == filial.id,
        )
        .order_by(MovimentacaoEstoque.created_at.desc(), MovimentacaoEstoque.id.desc())
    )
    return (await db.execute(stmt)).scalars().all()
