from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app import estoque_svc
from app.auth import exige_perfil, get_usuario_atual
from app.database import get_db
from app.filiais_svc import definir_matriz, garantir_matriz
from app.models import ConfiguracaoEmpresa, Filial, Pedido, Perfil, Usuario
from app.schemas.filial import FilialAtualizacao, FilialEntrada, FilialSaida
from app.security import cliente_ip

router = APIRouter(prefix="/filiais", tags=["filiais"])


@router.get("", response_model=list[FilialSaida])
async def listar(
    ativas: bool | None = None,
    _: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    await garantir_matriz(db)
    stmt = select(Filial).order_by(Filial.eh_matriz.desc(), Filial.nome)
    if ativas is True:
        stmt = stmt.where(Filial.ativa.is_(True))
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=FilialSaida, status_code=201)
async def criar(
    dados: FilialEntrada,
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    await garantir_matriz(db)
    existe = await db.execute(select(Filial).where(Filial.codigo == dados.codigo))
    if existe.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=f"Código '{dados.codigo}' já existe")

    filial = Filial(**dados.model_dump())
    db.add(filial)
    await db.flush()
    criados = await estoque_svc.semear_filial_nova(db, filial.id)
    if dados.eh_matriz:
        await definir_matriz(db, filial.id)
        cfg = await db.get(ConfiguracaoEmpresa, 1)
        if cfg is not None:
            cfg.unidade_nome = filial.nome
    await db.commit()
    await db.refresh(filial)
    await auditoria.registrar(
        db,
        acao="filial.criar",
        recurso="filiais",
        recurso_id=filial.id,
        detalhe=f"{filial.codigo}:{filial.nome} estoques_zerados={criados}",
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return filial


@router.patch("/{filial_id}", response_model=FilialSaida)
async def atualizar(
    filial_id: int,
    dados: FilialAtualizacao,
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    filial = await db.get(Filial, filial_id)
    if filial is None:
        raise HTTPException(status_code=404, detail="Filial não encontrada")

    mudancas = dados.model_dump(exclude_unset=True)
    if "codigo" in mudancas and mudancas["codigo"] != filial.codigo:
        conflito = await db.execute(select(Filial).where(Filial.codigo == mudancas["codigo"]))
        if conflito.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail=f"Código '{mudancas['codigo']}' já existe")

    if mudancas.get("ativa") is False and filial.eh_matriz:
        raise HTTPException(status_code=409, detail="Não é possível desativar a matriz")

    tornar_matriz = mudancas.pop("eh_matriz", None)
    for campo, valor in mudancas.items():
        setattr(filial, campo, valor)

    if tornar_matriz is True:
        await definir_matriz(db, filial.id)
        filial.eh_matriz = True
        cfg = await db.get(ConfiguracaoEmpresa, 1)
        if cfg is not None:
            cfg.unidade_nome = filial.nome
    elif tornar_matriz is False and filial.eh_matriz:
        raise HTTPException(status_code=409, detail="Defina outra filial como matriz antes de remover o flag")

    await db.commit()
    await db.refresh(filial)
    await auditoria.registrar(
        db,
        acao="filial.atualizar",
        recurso="filiais",
        recurso_id=filial.id,
        detalhe=f"campos={list(dados.model_dump(exclude_unset=True).keys())}",
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return filial


@router.delete("/{filial_id}", status_code=204)
async def desativar(
    filial_id: int,
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete: desativa a filial (não remove histórico de pedidos)."""
    filial = await db.get(Filial, filial_id)
    if filial is None:
        raise HTTPException(status_code=404, detail="Filial não encontrada")
    if filial.eh_matriz:
        raise HTTPException(status_code=409, detail="Não é possível desativar a matriz")

    pedidos = await db.execute(select(Pedido.id).where(Pedido.filial_id == filial_id).limit(1))
    # mesmo com pedidos, só desativa
    _ = pedidos.scalar_one_or_none()
    filial.ativa = False
    await db.commit()
    await auditoria.registrar(
        db,
        acao="filial.desativar",
        recurso="filiais",
        recurso_id=filial.id,
        detalhe=filial.codigo,
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return None
