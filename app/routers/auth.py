from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auth as auth_service
from app.auth import criar_token, get_usuario_atual
from app.database import get_db
from app.models import Perfil, Usuario
from app.schemas.auth import LoginEntrada, TokenSaida, UsuarioCriacao, UsuarioSaida

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenSaida)
async def login(dados: LoginEntrada, db: AsyncSession = Depends(get_db)):
    usuario = await auth_service.autenticar(dados.email, dados.senha, db)
    if usuario is None:
        raise HTTPException(status_code=401, detail="Email ou senha incorretos")
    return TokenSaida(access_token=criar_token(usuario))


@router.get("/me", response_model=UsuarioSaida)
async def me(usuario: Usuario = Depends(get_usuario_atual)):
    return usuario


@router.post("/usuarios", response_model=UsuarioSaida, status_code=201)
async def criar_usuario(
    dados: UsuarioCriacao,
    usuario: Usuario = Depends(auth_service.exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    if dados.perfil not in (p.value for p in Perfil):
        raise HTTPException(status_code=422, detail="Perfil inválido (admin | vendedor | estoquista)")
    existe = await db.execute(select(Usuario).where(Usuario.email == dados.email))
    if existe.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=f"Email '{dados.email}' já cadastrado")
    novo = Usuario(
        nome=dados.nome,
        email=dados.email,
        senha_hash=auth_service.hash_senha(dados.senha),
        perfil=Perfil(dados.perfil),
    )
    db.add(novo)
    await db.commit()
    await db.refresh(novo)
    return novo
