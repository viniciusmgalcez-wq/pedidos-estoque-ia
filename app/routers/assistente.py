from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.assistente import execucao, orquestrador
from app.assistente.orquestrador import PerguntaErro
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
    # A orquestração (LLM → fallback → validar → executar, com auditoria) vive
    # em app/assistente/orquestrador.py — compartilhada com o copiloto do
    # Telegram (T-08). Os erros tipados mantêm os mesmos status HTTP de antes:
    # 503 (sem chave/cota + sem template), 502 (LLM falhou + sem template),
    # 422 (SQL bloqueado) e 400 (erro de execução).
    try:
        sql, colunas, linhas = await orquestrador.perguntar(
            db, dados.pergunta, usuario=usuario, ip=cliente_ip(request)
        )
    except PerguntaErro as e:
        raise HTTPException(status_code=e.status_code, detail=e.mensagem)
    return RespostaSaida(
        sql=sql,
        colunas=colunas,
        linhas=linhas,
        interpretacao=execucao.interpretar(dados.pergunta, colunas, linhas),
    )
