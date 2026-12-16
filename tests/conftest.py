import os

# Rate limit global atrapalharia a suíte (muitos logins no mesmo IP).
os.environ["RATE_LIMIT_DISABLED"] = "1"

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.filiais_svc import garantir_matriz
from app.main import app
from app.models import Cliente, EstoqueFilial, Perfil, Produto, Usuario
from app.auth import hash_senha
import app.security as security_mod

security_mod.RATE_LIMIT_DISABLED = True
security_mod.rate_limiter.reset()

DB_TESTE = os.environ.get(
    "DB_TESTE_URL", "postgresql+asyncpg://app:app@localhost:5432/app_test"
)
BANCO_TESTE = DB_TESTE.rsplit("/", 1)[-1]


@pytest.fixture(scope="session", autouse=True)
async def _banco_teste():
    # Cria o banco de teste e o schema, uma vez por sessão.
    admin_engine = create_async_engine(
        "postgresql+asyncpg://app:app@localhost:5432/postgres", isolation_level="AUTOCOMMIT"
    )
    async with admin_engine.connect() as conn:
        existe = await conn.execute(text(f"SELECT 1 FROM pg_database WHERE datname = '{BANCO_TESTE}'"))
        if existe.scalar() is None:
            await conn.execute(text(f'CREATE DATABASE "{BANCO_TESTE}"'))
    await admin_engine.dispose()

    engine = create_async_engine(DB_TESTE)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest_asyncio.fixture
async def engine(_banco_teste):
    engine = create_async_engine(DB_TESTE, pool_size=10, max_overflow=0)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def limpar_tabelas(engine):
    yield
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE auditoria_eventos, configuracoes_empresa, movimentacoes_estoque, "
                "estoques_filial, itens_pedido, pedidos, produtos, clientes, usuarios, filiais "
                "RESTART IDENTITY CASCADE"
            )
        )


@pytest_asyncio.fixture
async def db(engine, limpar_tabelas):
    fabrica = async_sessionmaker(engine, expire_on_commit=False)
    async with fabrica() as session:
        yield session


@pytest_asyncio.fixture
async def cliente_http(engine, limpar_tabelas):
    fabrica = async_sessionmaker(engine, expire_on_commit=False)

    async def sobrescreve_get_db():
        async with fabrica() as session:
            yield session

    app.dependency_overrides[get_db] = sobrescreve_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://teste")
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def usuarios(db):
    matriz = await garantir_matriz(db)

    async def criar(perfil: Perfil, email: str, senha: str = "senha123") -> Usuario:
        u = Usuario(
            nome=email.split("@")[0],
            email=email,
            senha_hash=hash_senha(senha),
            perfil=perfil,
            filial_id=matriz.id,
        )
        db.add(u)
        await db.commit()
        await db.refresh(u)
        return u

    return {
        "admin": await criar(Perfil.admin, "admin@teste"),
        "vendedor": await criar(Perfil.vendedor, "vendedor@teste"),
        "estoquista": await criar(Perfil.estoquista, "estoquista@teste"),
    }


@pytest_asyncio.fixture
async def tokens(cliente_http, usuarios):
    tokens = {}
    for nome, senha in [("admin", "senha123"), ("vendedor", "senha123"), ("estoquista", "senha123")]:
        resp = await cliente_http.post("/auth/login", json={"email": f"{nome}@teste", "senha": senha})
        assert resp.status_code == 200, resp.text
        tokens[nome] = resp.json()["access_token"]
    return tokens


@pytest.fixture
def headers(tokens):
    def _h(nome: str) -> dict:
        return {"Authorization": f"Bearer {tokens[nome]}"}

    return _h


@pytest_asyncio.fixture
async def produto(db):
    matriz = await garantir_matriz(db)
    p = Produto(sku="SKU-A", nome="Teclado", preco_centavos=15000, estoque_atual=5, estoque_minimo=2)
    db.add(p)
    await db.flush()
    db.add(
        EstoqueFilial(
            produto_id=p.id,
            filial_id=matriz.id,
            estoque_atual=5,
            estoque_minimo=2,
        )
    )
    await db.commit()
    await db.refresh(p)
    return p


@pytest_asyncio.fixture
async def cliente(db):
    c = Cliente(nome="Maria", documento="123.456.789-00", email="maria@x.com")
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c
