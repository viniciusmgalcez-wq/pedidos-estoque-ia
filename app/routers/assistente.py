from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import auditoria
from app.assistente import execucao
from app.assistente.fallback import gerar_sql_fallback
from app.assistente.validador import SQLError, gerar_sql_via_llm, validar_sql
from app.auth import get_usuario_atual
from app.database import get_db
from app.models import Usuario
from app.security import cliente_ip
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/assistente", tags=["assistente"])


class PerguntaEntrada(BaseModel):
    pergunta: str = Field(min_length=1, max_length=500)


class RespostaSaida(BaseModel):
    sql: str
    colunas: list[str]
    linhas: list[list]
    interpretacao: str


@router.post("/perguntar", response_model=RespostaSaida)
async def perguntar(
    dados: PerguntaEntrada,
    request: Request,
    usuario: Usuario = Depends(get_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    if not dados.pergunta.strip():
        raise HTTPException(status_code=422, detail="Pergunta vazia")
    try:
        sql = await gerar_sql_via_llm(dados.pergunta)
    except RuntimeError as e:
        try:
            sql = gerar_sql_fallback(dados.pergunta)
        except LookupError as sem_template:
            raise HTTPException(status_code=503, detail=f"{e} {sem_template}")
    except Exception:
        try:
            sql = gerar_sql_fallback(dados.pergunta)
        except LookupError:
            raise HTTPException(status_code=502, detail="LLM indisponível e sem template para essa pergunta")
    try:
        sql = validar_sql(sql)
    except SQLError as e:
        await auditoria.registrar(
            db,
            acao="assistente.sql_bloqueado",
            recurso="assistente",
            detalhe=str(e)[:200],
            sucesso=False,
            ip=cliente_ip(request),
            usuario_id=usuario.id,
        )
        raise HTTPException(status_code=422, detail=f"SQL gerado foi bloqueado: {e}")
    try:
        colunas, linhas = await execucao.executar_sql(sql)
    except SQLError as e:
        raise HTTPException(status_code=422, detail=f"SQL bloqueado: {e}")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Erro ao executar consulta: {e}")

    await auditoria.registrar(
        db,
        acao="assistente.perguntar",
        recurso="assistente",
        detalhe=dados.pergunta.strip()[:200],
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return RespostaSaida(
        sql=sql,
        colunas=colunas,
        linhas=linhas,
        interpretacao=execucao.interpretar(dados.pergunta, colunas, linhas),
    )
