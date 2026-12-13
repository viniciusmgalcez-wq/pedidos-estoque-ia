import asyncpg

from app.assistente.fallback import gerar_sql_fallback
from app.assistente.validador import ESQUEMA_PARA_PROMPT, SQLError, validar_sql
from app.config import get_settings


async def executar_sql(sql: str) -> tuple[list[str], list[list]]:
    """Executa SELECT validado com o usuário read-only e devolve (colunas, linhas)."""
    sql = validar_sql(sql)
    conn = await asyncpg.connect(get_settings().assistente_db_url)
    try:
        # Cinto e suspensório: a conexão inteira fica em modo somente leitura.
        await conn.execute("SET TRANSACTION READ ONLY")
        stmt = await conn.prepare(sql)
        registros = await stmt.fetch()
        colunas = [attr.name for attr in stmt.get_attributes()]
        linhas = [[v for v in r.values()] for r in registros]
        return colunas, linhas
    finally:
        await conn.close()


def interpretar(pergunta: str, colunas: list[str], linhas: list[list]) -> str:
    n = len(linhas)
    if n == 0:
        return "Nenhum resultado encontrado."
    base = f"{n} linha(s) para '{pergunta}'."
    if colunas:
        base += f" Colunas: {', '.join(colunas)}."
    return base
