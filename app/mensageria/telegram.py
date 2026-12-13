"""Cliente Telegram Bot API (somente envio)."""

from __future__ import annotations

import logging

import httpx

from app.config import get_settings

log = logging.getLogger("mensageria.telegram")

TELEGRAM_API = "https://api.telegram.org"


class TelegramErro(Exception):
    """Falha ao enviar mensagem ao Telegram."""


def telegram_configurado() -> bool:
    cfg = get_settings()
    return bool(cfg.telegram_bot_token.strip() and cfg.telegram_chat_id.strip())


async def enviar_mensagem(texto: str, *, chat_id: str | None = None) -> dict:
    """Envia texto MarkdownV2-safe como HTML simples (parse_mode HTML)."""
    cfg = get_settings()
    token = cfg.telegram_bot_token.strip()
    destino = (chat_id or cfg.telegram_chat_id).strip()
    if not token or not destino:
        raise TelegramErro("Telegram não configurado (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID)")

    url = f"{TELEGRAM_API}/bot{token}/sendMessage"
    payload = {
        "chat_id": destino,
        "text": texto[:3900],
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as cliente:
            resp = await cliente.post(url, json=payload)
    except httpx.HTTPError as exc:
        raise TelegramErro(f"Falha de rede ao chamar Telegram: {exc}") from exc

    if resp.status_code >= 400:
        detalhe = resp.text[:300]
        raise TelegramErro(f"Telegram HTTP {resp.status_code}: {detalhe}")

    corpo = resp.json()
    if not corpo.get("ok"):
        raise TelegramErro(f"Telegram rejeitou: {corpo.get('description', corpo)}")
    return corpo


def escapar_html(texto: str) -> str:
    return (
        str(texto)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def formatar_alerta_estoque(
    *,
    empresa: str,
    unidade: str,
    sku: str,
    nome: str,
    estoque_atual: int,
    estoque_minimo: int,
    origem: str,
) -> str:
    nivel = "CRÍTICO (zerado)" if estoque_atual <= 0 else "abaixo do mínimo"
    return (
        f"⚠️ <b>Alerta de estoque</b>\n"
        f"<b>{escapar_html(empresa)}</b> · {escapar_html(unidade)}\n\n"
        f"Produto: <b>{escapar_html(nome)}</b>\n"
        f"SKU: <code>{escapar_html(sku)}</code>\n"
        f"Situação: <b>{nivel}</b>\n"
        f"Saldo: <b>{estoque_atual}</b> (mínimo {estoque_minimo})\n"
        f"Origem: {escapar_html(origem)}"
    )


def formatar_teste(empresa: str, unidade: str) -> str:
    return (
        f"✅ <b>Teste de mensageria</b>\n"
        f"<b>{escapar_html(empresa)}</b> · {escapar_html(unidade)}\n\n"
        f"Canal Telegram conectado ao Pedidos &amp; Estoque IA."
    )
