"""Orquestração compartilhada do assistente (T-08).

Extrai de app/routers/assistente.py o pipeline da consulta:
gerar_sql_via_llm → gerar_sql_fallback → validar_sql → execucao.executar_sql,
com tratamento de RuntimeError/Exception, auditoria e mapeamento de erro.

Usado por:
- app/routers/assistente.py (POST /assistente/perguntar — converte os erros
  tipados deste módulo em HTTPException com os mesmos status de antes);
- app/mensageria/copiloto.py (mensagem livre do chat — converte os erros em
  mensagens amigáveis de Telegram).

Erros tipados (PerguntaErro.status_code guarda o status HTTP equivalente):
- 503: LLM sem chave/cota (RuntimeError) e sem template para a pergunta;
- 502: LLM falhou por outro motivo e sem template;
- 422: SQL gerado/executável foi bloqueado pelo validador;
- 400: erro ao executar a consulta no banco.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.assistente import execucao
from app.assistente.fallback import gerar_sql_fallback
from app.assistente.validador import SQLError, gerar_sql_via_llm, validar_sql
from app.models import Usuario


class PerguntaErro(Exception):
    """Falha no pipeline do assistente, com o status HTTP equivalente.

    `mensagem` é o detalhe que o endpoint HTTP expõe; `dica`, quando presente,
    é uma orientação amigável para interfaces de chat (lista do fallback).
    """

    def __init__(self, status_code: int, mensagem: str, dica: str | None = None):
        super().__init__(mensagem)
        self.status_code = status_code
        self.mensagem = mensagem
        self.dica = dica


async def perguntar(
    db: AsyncSession,
    pergunta: str,
    *,
    usuario: Usuario,
    ip: str = "",
) -> tuple[str, list[str], list[list]]:
    """Executa a pergunta pelo pipeline completo e devolve (sql, colunas, linhas).

    Levanta PerguntaErro em qualquer falha (status HTTP equivalente no atributo
    `status_code`). Audita sucesso (`assistente.perguntar`) e SQL bloqueado
    (`assistente.sql_bloqueado`) — constitution nº 5.
    """
    pergunta = pergunta.strip() if pergunta else ""
    if not pergunta:
        raise PerguntaErro(422, "Pergunta vazia")

    # 1) LLM; se indisponível, 2) fallback por templates (constitution nº 7).
    try:
        sql = await gerar_sql_via_llm(pergunta)
    except RuntimeError as e:
        try:
            sql = gerar_sql_fallback(pergunta)
        except LookupError as sem_template:
            raise PerguntaErro(
                503, f"{e} {sem_template}", dica=str(sem_template)
            )
    except Exception:
        try:
            sql = gerar_sql_fallback(pergunta)
        except LookupError as sem_template:
            raise PerguntaErro(
                502,
                "LLM indisponível e sem template para essa pergunta",
                dica=str(sem_template),
            )

    # 3) Validação de segurança (somente SELECT, allowlist, LIMIT).
    try:
        sql = validar_sql(sql)
    except SQLError as e:
        await auditoria.registrar(
            db,
            acao="assistente.sql_bloqueado",
            recurso="assistente",
            detalhe=str(e)[:200],
            sucesso=False,
            ip=ip,
            usuario_id=usuario.id,
        )
        raise PerguntaErro(422, f"SQL gerado foi bloqueado: {e}")

    # 4) Execução com o usuário read-only.
    try:
        colunas, linhas = await execucao.executar_sql(sql)
    except SQLError as e:
        raise PerguntaErro(422, f"SQL bloqueado: {e}")
    except Exception as e:
        raise PerguntaErro(400, f"Erro ao executar consulta: {e}")

    await auditoria.registrar(
        db,
        acao="assistente.perguntar",
        recurso="assistente",
        detalhe=pergunta[:200],
        ip=ip,
        usuario_id=usuario.id,
    )
    return sql, colunas, linhas
