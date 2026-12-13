from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import select

from app import auth as auth_service
from app.database import SessionLocal
from app.models import Perfil, Usuario
from app.routers import assistente, auth, clientes, dashboard, pedidos, produtos

SENHA_ADMIN_PADRAO = "admin123"


async def _garantir_admin() -> None:
    async with SessionLocal() as db:
        existe = await db.execute(select(Usuario).where(Usuario.email == "admin@local"))
        if existe.scalar_one_or_none() is None:
            db.add(
                Usuario(
                    nome="Admin",
                    email="admin@local",
                    senha_hash=auth_service.hash_senha(SENHA_ADMIN_PADRAO),
                    perfil=Perfil.admin,
                )
            )
            await db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _garantir_admin()
    yield


app = FastAPI(title="Pedidos & Estoque IA", version="0.1.0", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(produtos.router)
app.include_router(clientes.router)
app.include_router(pedidos.router)
app.include_router(dashboard.router)
app.include_router(assistente.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
