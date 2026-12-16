import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria as auditoria_svc
from app import auth as auth_service
from app.config import get_settings
from app.database import SessionLocal
from app.models import Perfil, Usuario, VinculoTelegram
from app.filiais_svc import garantir_matriz
from app.mensageria import copiloto, polling, resumo, telegram
from app.routers import assistente, auditoria, auth, clientes, configuracoes, dashboard, filiais, lote, mensageria, pedidos, produtos
from app.security import SecurityHeadersMiddleware, rate_limit_asgi

SENHA_ADMIN_PADRAO = os.environ.get("ADMIN_SENHA_INICIAL", "admin123")


async def _garantir_admin() -> None:
    async with SessionLocal() as db:
        matriz = await garantir_matriz(db)
        existe = await db.execute(select(Usuario).where(Usuario.email == "admin@local"))
        if existe.scalar_one_or_none() is None:
            db.add(
                Usuario(
                    nome="Admin",
                    email="admin@local",
                    senha_hash=auth_service.hash_senha(SENHA_ADMIN_PADRAO),
                    perfil=Perfil.admin,
                    filial_id=matriz.id,
                )
            )
            await db.commit()


async def _migrar_chat_legado(db: AsyncSession | None = None) -> None:
    """RF-01: na primeira execução, migra o telegram_chat_id da config (env) para um
    vínculo do admin e limpa o campo da config (mantendo o token). Idempotente: roda
    apenas se nenhum vínculo existir ainda."""
    cfg = get_settings()
    chat_legado = cfg.telegram_chat_id.strip()
    if not chat_legado:
        return

    própria = db is None
    if própria:
        db = SessionLocal()
    try:
        ja_tem_vinculo = await db.scalar(select(VinculoTelegram.id).limit(1))
        if ja_tem_vinculo is not None:
            return
        admin = (
            await db.execute(
                select(Usuario)
                .where(Usuario.perfil == Perfil.admin, Usuario.ativo.is_(True))
                .order_by(Usuario.id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if admin is None:
            return
        db.add(VinculoTelegram(usuario_id=admin.id, chat_id=chat_legado))
        await db.commit()
        cfg.telegram_chat_id = ""  # migração feita: limpa o chat, mantém o token
        await auditoria_svc.registrar(
            db,
            acao="telegram.vinculo_migrar",
            recurso="vinculos_telegram",
            recurso_id=admin.id,
            detalhe=f"usuario_id={admin.id} chat={telegram.mascarar_chat(chat_legado)} origem=config_legada",
        )
    finally:
        if própria:
            await db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _garantir_admin()
    await _migrar_chat_legado()
    # T-07: handler determinístico do copiloto (comandos + recusa de chat desconhecido)
    polling.definir_handler(copiloto.handler)
    # T-06: task de long polling do Telegram (kill switch: TELEGRAM_POLLING_DISABLED=1)
    task_polling = polling.iniciar_polling()
    # T-14 (RF-10): agendador do resumo diário — chama enviar_resumos a cada minuto.
    # Kill switch reutilizado: TELEGRAM_POLLING_DISABLED=1 desativa polling E este agendador.
    task_resumos = resumo.iniciar_agendador()
    try:
        yield
    finally:
        await polling.parar_polling(task_polling)
        await resumo.parar_agendador(task_resumos)


app = FastAPI(title="Pedidos & Estoque IA", version="0.2.0", lifespan=lifespan)

cfg = get_settings()
origens = [o.strip() for o in cfg.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origens or ["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Filial-Id"],
    max_age=600,
)
app.add_middleware(SecurityHeadersMiddleware)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    return await rate_limit_asgi(request, call_next)


app.include_router(auth.router)
app.include_router(produtos.router)
app.include_router(clientes.router)
app.include_router(pedidos.router)
app.include_router(dashboard.router)
app.include_router(assistente.router)
app.include_router(configuracoes.router)
app.include_router(filiais.router)
app.include_router(lote.router)
app.include_router(auditoria.router)
app.include_router(mensageria.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
