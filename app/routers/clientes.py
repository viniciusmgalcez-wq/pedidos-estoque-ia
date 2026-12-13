from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import exige_perfil, get_usuario_atual
from app.database import get_db
from app.models import Cliente, Perfil, Usuario
from app.schemas.cliente import ClienteAtualizacao, ClienteEntrada, ClienteSaida

router = APIRouter(prefix="/clientes", tags=["clientes"])


@router.get("", response_model=list[ClienteSaida])
async def listar(
    _: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    clientes = (
        await db.execute(select(Cliente).order_by(Cliente.nome))
    ).scalars().all()
    return clientes


@router.post("", response_model=ClienteSaida, status_code=201)
async def criar(
    dados: ClienteEntrada,
    _: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.vendedor)),
    db: AsyncSession = Depends(get_db),
):
    existe = await db.execute(select(Cliente).where(Cliente.documento == dados.documento))
    if existe.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Documento já cadastrado")
    cliente = Cliente(**dados.model_dump())
    db.add(cliente)
    await db.commit()
    await db.refresh(cliente)
    return cliente


@router.patch("/{cliente_id}", response_model=ClienteSaida)
async def atualizar(
    cliente_id: int,
    dados: ClienteAtualizacao,
    _: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.vendedor)),
    db: AsyncSession = Depends(get_db),
):
    cliente = await db.get(Cliente, cliente_id)
    if cliente is None:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(cliente, campo, valor)
    await db.commit()
    await db.refresh(cliente)
    return cliente
