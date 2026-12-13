from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from app.assistente import execucao
from app.assistente.fallback import gerar_sql_fallback
from app.assistente.validador import SQLError, gerar_sql_via_llm, validar_sql
from app.auth import get_usuario_atual
from app.models import Usuario
router = APIRouter(prefix="/assistente", tags=["assistente"])
class PerguntaEntrada(BaseModel):
    pergunta: str
class RespostaSaida(BaseModel):
    sql: str
    colunas: list[str]
    linhas: list[list]
    interpretacao: str
@router.post("/perguntar", response_model=RespostaSaida)
async def perguntar(
    dados: PerguntaEntrada,
    _: Usuario = Depends(get_usuario_atual),
):
    if not dados.pergunta.strip():
        raise HTTPException(status_code=422, detail="Pergunta vazia")
    try:
        sql = await gerar_sql_via_llm(dados.pergunta)
    except RuntimeError:
        try:
            sql = gerar_sql_fallback(dados.pergunta)
        except LookupError as e:
            raise HTTPException(status_code=422, detail=str(e))
    except Exception:
        # LLM indisponível (rede, rate limit, resposta inesperada): cai para os templates locais
        try:
            sql = gerar_sql_fallback(dados.pergunta)
        except LookupError:
            raise HTTPException(status_code=502, detail="LLM indisponível e sem template para essa pergunta")
    try:
        sql = validar_sql(sql)  # a execução revalida; aqui falha cedo com 422
    except SQLError as e:
        raise HTTPException(status_code=422, detail=f"SQL gerado foi bloqueado: {e}")
    try:
        colunas, linhas = await execucao.executar_sql(sql)
    except SQLError as e:
        raise HTTPException(status_code=422, detail=f"SQL bloqueado: {e}")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Erro ao executar consulta: {e}")
    return RespostaSaida(
        sql=sql,
        colunas=colunas,
        linhas=linhas,
        interpretacao=execucao.interpretar(dados.pergunta, colunas, linhas),
    )
