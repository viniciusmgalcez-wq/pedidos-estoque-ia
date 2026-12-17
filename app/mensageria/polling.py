"""Polling do Telegram Bot API (getUpdates) com idempotência — T-06.

Task asyncio iniciada no lifespan (app/main.py). Regras:
- Long polling em getUpdates (timeout ~25s), offset = último update_id + 1;
- Backoff exponencial em erro (1s, 2s, 4s, … máx 60s);
- Nunca bloqueia o event loop (httpx.AsyncClient);
- Kill switch: TELEGRAM_POLLING_DISABLED=1 impede a task de rodar;
- Idempotência: o mesmo update_id nunca é processado 2x (offset + registro
  em memória dos últimos processados);
- Mensagens delegadas a um handler registrável (implementado na T-07);
  o padrão é um no-op com log.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque
from typing import Any, Awaitable, Callable

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import SessionLocal
from app.mensageria.telegram import TELEGRAM_API, mascarar_chat

log = logging.getLogger("mensageria.polling")

LONG_POLL_TIMEOUT_S = 25
BACKOFF_MAX_S = 60.0
PROCESSADOS_LIMITE = 1000

# Assinatura do handler delegável: handler(mensagem, chat_id, db).
# `mensagem` é o resultado de parse_mensagem (dict com tipo/comando/argumentos/texto).
HandlerMensagem = Callable[[dict, str, AsyncSession], Awaitable[None]]

_handler: HandlerMensagem | None = None
_task: asyncio.Task | None = None


class TelegramPollingErro(Exception):
    """Falha ao consultar getUpdates."""


def definir_handler(handler: HandlerMensagem | None) -> None:
    """Registra o handler das mensagens do bot (implementado na T-07)."""
    global _handler
    _handler = handler


async def handler_padrao(mensagem: dict, chat_id: str, db: AsyncSession) -> None:
    """No-op padrão: apenas registra em log (chat mascarado — constitution nº 6)."""
    log.info(
        "mensagem recebida sem handler registrado: chat=%s tipo=%s",
        mascarar_chat(chat_id),
        mensagem.get("tipo"),
    )


# --- parser -----------------------------------------------------------------


def parse_mensagem(texto: str) -> dict:
    """Classifica o texto de uma mensagem.

    Texto começando com "/" → tipo "comando" (comando case-insensitive,
    aceita sufixo @nome_do_bot; argumentos = resto da linha).
    Qualquer outro texto → tipo "livre".
    """
    texto = (texto or "").strip()
    if texto.startswith("/"):
        partes = texto[1:].split(None, 1)
        comando = (partes[0] if partes else "").lower().split("@", 1)[0]
        argumentos = partes[1].strip() if len(partes) > 1 else ""
        return {"tipo": "comando", "comando": comando, "argumentos": argumentos, "texto": texto}
    return {"tipo": "livre", "comando": "", "argumentos": "", "texto": texto}


def atraso_backoff(tentativas: int) -> float:
    """Backoff exponencial (1s, 2s, 4s, …) limitado a 60s."""
    return min(BACKOFF_MAX_S, 2.0 ** max(0, tentativas))


def extrair_mensagem(update: dict) -> tuple[dict, str] | None:
    """Extrai (mensagem parseada, chat_id) de um update; None se não há texto."""
    msg = update.get("message") or update.get("edited_message")
    if not isinstance(msg, dict):
        return None
    texto = (msg.get("text") or "").strip()
    chat_id = str((msg.get("chat") or {}).get("id", ""))
    return parse_mensagem(texto), chat_id


# --- cliente getUpdates -----------------------------------------------------


async def buscar_updates(
    client: httpx.AsyncClient, offset: int, timeout: int = LONG_POLL_TIMEOUT_S
) -> list[dict]:
    """Long polling em getUpdates. Nunca bloqueia o event loop (httpx async)."""
    cfg = get_settings()
    url = f"{TELEGRAM_API}/bot{cfg.telegram_bot_token}/getUpdates"
    resp = await client.get(
        url, params={"offset": offset, "timeout": timeout}, timeout=timeout + 5
    )
    resp.raise_for_status()
    dados = resp.json()
    if not dados.get("ok"):
        raise TelegramPollingErro(f"getUpdates falhou: {dados}")
    return dados.get("result", [])


# --- poller -----------------------------------------------------------------


class TelegramPoller:
    """Loop de long polling com idempotência em memória.

    O offset avança para último update_id + 1 e os últimos update_ids
    processados ficam registrados em um deque/set limitados — o mesmo
    update nunca é entregue ao handler duas vezes.
    """

    def __init__(
        self,
        handler: HandlerMensagem | None = None,
        buscar: Callable[..., Awaitable[list[dict]]] | None = None,
        fabrica_db: Any = SessionLocal,
    ) -> None:
        self._handler = handler
        self._buscar = buscar  # None → busca via buscar_updates (resolvida na chamada)
        self._fabrica_db = fabrica_db
        self._offset = 0
        self._processados: deque[int] = deque(maxlen=PROCESSADOS_LIMITE)
        self._vistos: set[int] = set()

    # -- idempotência --------------------------------------------------------

    def ja_processado(self, update_id: int) -> bool:
        return update_id in self._vistos

    def _registrar_processado(self, update_id: int) -> None:
        if len(self._processados) == self._processados.maxlen:
            self._vistos.discard(self._processados.popleft())
        self._processados.append(update_id)
        self._vistos.add(update_id)

    def _avancar_offset(self, updates: list[dict]) -> None:
        ids = [u["update_id"] for u in updates if isinstance(u.get("update_id"), int)]
        if ids:
            self._offset = max(self._offset, max(ids) + 1)

    # -- processamento -------------------------------------------------------

    async def processar_updates(self, updates: list[dict]) -> None:
        """Processa cada update no máximo uma vez (idempotente)."""
        self._avancar_offset(updates)
        mensagens: list[tuple[dict, str]] = []
        for update in updates:
            update_id = update.get("update_id")
            if not isinstance(update_id, int) or self.ja_processado(update_id):
                continue
            extraida = extrair_mensagem(update)
            if extraida is not None:
                mensagens.append(extraida)
            self._registrar_processado(update_id)
        if not mensagens:
            return

        handler = self._handler or _handler or handler_padrao
        async with self._fabrica_db() as db:
            for mensagem, chat_id in mensagens:
                try:
                    await handler(mensagem, chat_id, db)
                except Exception:  # noqa: BLE001 — degrada, não quebra (constitution nº 7)
                    log.exception("erro no handler de mensagem: chat=%s", mascarar_chat(chat_id))
                    # T-R03b: falha no meio do lote (ex.: flush violando constraint)
                    # deixa a sessão inválida (PendingRollbackError) para as
                    # mensagens seguintes — desfaz o estado sujo antes de seguir.
                    await db.rollback()

    # -- loop principal --------------------------------------------------------

    async def executar(self) -> None:
        """Roda o loop de polling até ser cancelado.

        Retorna imediatamente se o kill switch estiver ativo.
        """
        cfg = get_settings()
        if cfg.telegram_polling_disabled:
            log.info("polling do Telegram desativado (TELEGRAM_POLLING_DISABLED=1)")
            return

        tentativas = 0
        async with httpx.AsyncClient() as client:
            while True:
                try:
                    buscar = self._buscar or buscar_updates
                    updates = await buscar(client, self._offset, LONG_POLL_TIMEOUT_S)
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001 — backoff exponencial em erro
                    tentativas += 1
                    atraso = atraso_backoff(tentativas - 1)
                    log.warning(
                        "falha no polling (tentativa %d); nova tentativa em %.0fs",
                        tentativas,
                        atraso,
                    )
                    await asyncio.sleep(atraso)
                    continue
                tentativas = 0
                await self.processar_updates(updates)
                # Nunca bloquear/girar o event loop: devolve o controle a cada
                # ciclo e pausa quando o fetch não veio de um long polling real
                # (resultado vazio: a API já esperou ~25s; fonte rápida: evita spin).
                if not updates:
                    await asyncio.sleep(1)
                else:
                    await asyncio.sleep(0)


# --- ciclo de vida (lifespan) -------------------------------------------------


def iniciar_polling() -> asyncio.Task | None:
    """Cria a task de polling (a partir do lifespan do app).

    Retorna None (e não cria task) se o kill switch estiver ativo ou não
    houver token de bot configurado.
    """
    global _task
    cfg = get_settings()
    if cfg.telegram_polling_disabled:
        log.info("polling do Telegram não iniciado: TELEGRAM_POLLING_DISABLED=1")
        return None
    if not cfg.telegram_bot_token.strip():
        log.info("polling do Telegram não iniciado: sem telegram_bot_token configurado")
        return None
    if _task is not None and not _task.done():
        return _task  # já rodando
    _task = asyncio.get_running_loop().create_task(TelegramPoller().executar())
    log.info("polling do Telegram iniciado")
    return _task


async def parar_polling(task: asyncio.Task | None = None) -> None:
    """Cancela a task de polling com shutdown limpo (chamado no lifespan)."""
    global _task
    task = task if task is not None else _task
    _task = None
    if task is None or task.done():
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
