import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app import auth as auth_service
from app.config import get_settings
from app.database import SessionLocal
from app.models import Perfil, Usuario
from app.filiais_svc import garantir_matriz
from app.routers import assistente, auditoria, auth, clientes, configuracoes, dashboard, filiais, mensageria, pedidos, produtos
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _garantir_admin()
    yield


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
app.include_router(auditoria.router)
app.include_router(mensageria.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
