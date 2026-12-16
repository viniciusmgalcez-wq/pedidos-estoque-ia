from fastapi import APIRouter, Depends, HTTPException, Request
import re

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app import auth as auth_service
from app.auth import criar_token, get_usuario_atual
from app.database import get_db
from app.filiais_svc import garantir_matriz
from app.models import AuditoriaEvento, Filial, MovimentacaoEstoque, Pedido, Perfil, Usuario, VinculoTelegram
from app.schemas.auth import EMAIL_REGEX, AlterarSenhaEntrada, LoginEntrada, TokenSaida, UsuarioCriacao, UsuarioSaida
from app.schemas.configuracao import VinculoTelegramCriadoSaida, VinculoTelegramProprioCriacao, VinculoTelegramSaida
from app.mensageria import telegram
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
    if not re.fullmatch(EMAIL_REGEX, dados.email):
        raise HTTPException(status_code=422, detail="E-mail inválido. Use o formato nome@dominio (ex.: ana@empresa.com)")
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


@router.delete("/usuarios/{usuario_id}", status_code=204)
async def remover_usuario(
    usuario_id: int,
    request: Request,
    usuario: Usuario = Depends(auth_service.exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    alvo = await db.get(Usuario, usuario_id)
    if alvo is None:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if alvo.id == usuario.id:
        raise HTTPException(status_code=400, detail="Você não pode remover o seu próprio acesso")
    if alvo.perfil == Perfil.admin:
        admins = await db.execute(
            select(func.count()).select_from(Usuario).where(Usuario.perfil == Perfil.admin, Usuario.ativo)
        )
        if (admins.scalar_one() or 0) <= 1:
            raise HTTPException(status_code=409, detail="É necessário pelo menos um administrador ativo")
    tem_pedidos = await db.execute(select(Pedido.id).where(Pedido.vendedor_id == alvo.id).limit(1))
    if tem_pedidos.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=409,
            detail="Este usuário tem pedidos no histórico e não pode ser removido. Desative o acesso em vez de remover.",
        )
    # preserva o histórico (auditoria e movimentações) sem manter a referência à conta
    await db.execute(update(AuditoriaEvento).where(AuditoriaEvento.usuario_id == alvo.id).values(usuario_id=None))
    await db.execute(update(MovimentacaoEstoque).where(MovimentacaoEstoque.usuario_id == alvo.id).values(usuario_id=None))
    await db.delete(alvo)
    await db.commit()
    await auditoria.registrar(
        db,
        acao="usuario.remover",
        recurso="usuarios",
        recurso_id=alvo.id,
        detalhe=f"email={alvo.email} perfil={alvo.perfil.value}",
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return None


# ---------------------------------------------------------------------------
# Vínculo do PRÓPRIO usuário com o Telegram (RF-01) — chat sempre mascarado
# ---------------------------------------------------------------------------


@router.get("/telegram", response_model=VinculoTelegramSaida | None)
async def meu_vinculo_telegram(
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    vinculo = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.usuario_id == usuario.id))
    return telegram.vinculo_saida(vinculo) if vinculo is not None else None


@router.post("/telegram", response_model=VinculoTelegramCriadoSaida, status_code=201)
async def criar_meu_vinculo_telegram(
    dados: VinculoTelegramProprioCriacao,
    request: Request,
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    existente = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.usuario_id == usuario.id))
    if existente is not None:
        raise HTTPException(status_code=409, detail="Você já possui um vínculo de Telegram. Remova-o antes de criar outro.")
    chat_id = dados.chat_id.strip()
    vinculo_chat = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.chat_id == chat_id))
    if vinculo_chat is not None:
        raise HTTPException(status_code=409, detail="Este chat já está vinculado a outro usuário")

    vinculo = VinculoTelegram(usuario_id=usuario.id, chat_id=chat_id)
    db.add(vinculo)
    await db.commit()
    await db.refresh(vinculo)
    teste_ok, teste_detalhe = await telegram.enviar_teste_vinculo(db, chat_id)
    await auditoria.registrar(
        db,
        acao="telegram.vinculo_criar",
        recurso="vinculos_telegram",
        recurso_id=vinculo.id,
        detalhe=(
            f"usuario_id={usuario.id} chat={telegram.mascarar_chat(chat_id)} "
            f"teste={'ok' if teste_ok else 'falhou: ' + teste_detalhe[:120]}"
        ),
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    saida = telegram.vinculo_saida(vinculo).model_dump()
    return VinculoTelegramCriadoSaida(**saida, teste_enviado=teste_ok, teste_detalhe=teste_detalhe)


@router.delete("/telegram", status_code=204)
async def remover_meu_vinculo_telegram(
    request: Request,
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    vinculo = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.usuario_id == usuario.id))
    if vinculo is None:
        raise HTTPException(status_code=404, detail="Você não possui um vínculo de Telegram")
    detalhe = f"usuario_id={usuario.id} chat={telegram.mascarar_chat(vinculo.chat_id)}"
    await db.delete(vinculo)
    await db.commit()
    await auditoria.registrar(
        db,
        acao="telegram.vinculo_remover",
        recurso="vinculos_telegram",
        recurso_id=vinculo.id,
        detalhe=detalhe,
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return None
