from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app import auth as auth_service
from app.auth import criar_token, get_usuario_atual
from app.database import get_db
from app.filiais_svc import garantir_matriz
from app.models import Filial, Perfil, Usuario
from app.schemas.auth import AlterarSenhaEntrada, LoginEntrada, TokenSaida, UsuarioCriacao, UsuarioSaida
from app.security import cliente_ip

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenSaida)
async def login(dados: LoginEntrada, request: Request, db: AsyncSession = Depends(get_db)):
    usuario = await auth_service.autenticar(str(dados.email), dados.senha, db)
    if usuario is None:
        await auditoria.registrar(
            db,
            acao="auth.login",
            recurso="usuarios",
            detalhe=f"falha email={dados.email}",
            sucesso=False,
            ip=cliente_ip(request),
        )
        raise HTTPException(status_code=401, detail="Email ou senha incorretos")
    await auditoria.registrar(
        db,
        acao="auth.login",
        recurso="usuarios",
        recurso_id=usuario.id,
        detalhe="ok",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return TokenSaida(access_token=criar_token(usuario))


@router.get("/me", response_model=UsuarioSaida)
async def me(usuario: Usuario = Depends(get_usuario_atual)):
    return usuario


@router.post("/alterar-senha")
async def alterar_senha(
    dados: AlterarSenhaEntrada,
    request: Request,
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    if not auth_service.verificar_senha(dados.senha_atual, usuario.senha_hash):
        raise HTTPException(status_code=401, detail="Senha atual incorreta")
    if dados.senha_atual == dados.senha_nova:
        raise HTTPException(status_code=422, detail="A nova senha deve ser diferente da atual")
    usuario.senha_hash = auth_service.hash_senha(dados.senha_nova)
    await db.commit()
    await auditoria.registrar(
        db,
        acao="auth.alterar_senha",
        recurso="usuarios",
        recurso_id=usuario.id,
        detalhe="ok",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return {"ok": True}


@router.post("/usuarios", response_model=UsuarioSaida, status_code=201)
async def criar_usuario(
    dados: UsuarioCriacao,
    request: Request,
    usuario: Usuario = Depends(auth_service.exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    if dados.perfil not in (p.value for p in Perfil):
        raise HTTPException(status_code=422, detail="Perfil inválido (admin | vendedor | estoquista)")
    existe = await db.execute(select(Usuario).where(Usuario.email == dados.email))
    if existe.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=f"Email '{dados.email}' já cadastrado")
    matriz = await garantir_matriz(db)
    filial_id = dados.filial_id or matriz.id
    if await db.get(Filial, filial_id) is None:
        raise HTTPException(status_code=404, detail="Filial não encontrada")
    novo = Usuario(
        nome=dados.nome.strip(),
        email=str(dados.email).lower(),
        senha_hash=auth_service.hash_senha(dados.senha),
        perfil=Perfil(dados.perfil),
        filial_id=filial_id,
    )
    db.add(novo)
    await db.commit()
    await db.refresh(novo)
    await auditoria.registrar(
        db,
        acao="usuario.criar",
        recurso="usuarios",
        recurso_id=novo.id,
        detalhe=f"perfil={novo.perfil.value}",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return novo
