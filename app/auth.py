from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models import Perfil, Usuario

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode(), bcrypt.gensalt()).decode()


def verificar_senha(senha: str, hash_str: str) -> bool:
    return bcrypt.checkpw(senha.encode(), hash_str.encode())


def criar_token(usuario: Usuario) -> str:
    cfg = get_settings()
    expira = datetime.now(timezone.utc) + timedelta(minutes=cfg.jwt_expira_min)
    payload = {
        "sub": str(usuario.id),
        "perfil": usuario.perfil.value,
        "nome": usuario.nome,
        "exp": expira,
    }
    return jwt.encode(payload, cfg.jwt_secret, algorithm=cfg.jwt_alg)


async def get_usuario_atual(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> Usuario:
    credenciais_invalidas = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais inválidas",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=[get_settings().jwt_alg])
        usuario_id = int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise credenciais_invalidas
    usuario = await db.get(Usuario, usuario_id)
    if usuario is None or not usuario.ativo:
        raise credenciais_invalidas
    return usuario


def exige_perfil(*perfis: Perfil):
    """Dependency factory: restringe a rota aos perfis informados."""

    async def _checar(usuario: Usuario = Depends(get_usuario_atual)) -> Usuario:
        if usuario.perfil not in perfis:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Perfil '{usuario.perfil.value}' sem permissão para esta operação",
            )
        return usuario

    return _checar


async def autenticar(email: str, senha: str, db: AsyncSession) -> Usuario | None:
    result = await db.execute(select(Usuario).where(Usuario.email == email))
    usuario = result.scalar_one_or_none()
    if usuario is None or not usuario.ativo or not verificar_senha(senha, usuario.senha_hash):
        return None
    return usuario
