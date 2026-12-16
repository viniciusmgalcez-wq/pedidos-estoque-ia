"""Cliente Telegram Bot API (somente envio)."""

from __future__ import annotations

import logging

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import ConfiguracaoEmpresa, Perfil, Usuario, VinculoTelegram
from app.schemas.configuracao import VinculoTelegramSaida

log = logging.getLogger("mensageria.telegram")

TELEGRAM_API = "https://api.telegram.org"


class TelegramErro(Exception):
    """Falha ao enviar mensagem ao Telegram."""


def mascarar_chat(chat_id: str) -> str:
    """Mascara o chat_id para exibição (constitution nº 6: nunca por inteiro)."""
    chat_id = (chat_id or "").strip()
    if len(chat_id) <= 4:
        return "****" if chat_id else ""
    return f"{chat_id[:2]}…{chat_id[-2:]}"


def vinculo_saida(vinculo) -> VinculoTelegramSaida:
    """Serializa um VínculoTelegram com o chat mascarado (nunca inteiro)."""
    return VinculoTelegramSaida(
        id=vinculo.id,
        usuario_id=vinculo.usuario_id,
        usuario_nome=vinculo.usuario.nome if vinculo.usuario is not None else "",
        chat_id_mascarado=mascarar_chat(vinculo.chat_id),
        horario_resumo=vinculo.horario_resumo,
        ativo=vinculo.ativo,
        created_at=vinculo.created_at,
    )


async def enviar_teste_vinculo(db: AsyncSession, chat_id: str) -> tuple[bool, str]:
    """Envia a mensagem de teste para o chat de um vínculo recém-criado.

    Degradável (constitution nº 7): em vez de levantar, retorna (False, motivo).
    """
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    texto = formatar_teste(
        cfg.empresa_nome if cfg else "Pedidos & Estoque",
        cfg.unidade_nome if cfg else "Matriz",
    )
    try:
        await enviar_mensagem(texto, chat_id=chat_id)
    except TelegramErro as exc:
        return False, str(exc)
    return True, "Mensagem de teste enviada"


def telegram_configurado() -> bool:
    """Basta o token (T-R01): o envio é por vínculo (enviar_para_usuario), não pelo
    chat global. O chat legado foi migrado para um vínculo do admin e limpo da
    config, então exigir TELEGRAM_CHAT_ID desligaria alertas com token válido."""
    cfg = get_settings()
    return bool(cfg.telegram_bot_token.strip())


async def chat_de_usuario(db: AsyncSession, usuario_id: int) -> str | None:
    """Chat do vínculo ATIVO do usuário (None se não houver vínculo ativo)."""
    vinculo = await db.scalar(
        select(VinculoTelegram).where(
            VinculoTelegram.usuario_id == usuario_id,
            VinculoTelegram.ativo.is_(True),
        )
    )
    return vinculo.chat_id if vinculo is not None else None


async def enviar_para_usuario(db: AsyncSession, usuario_id: int, texto: str) -> tuple[bool, str]:
    """Envia texto ao chat do vínculo ativo do usuário (T-05).

    Degradável (constitution nº 7): nunca levanta; retorna (ok, motivo).
    O motivo nunca expõe o chat_id por inteiro (constitution nº 6).
    """
    chat = await chat_de_usuario(db, usuario_id)
    if not chat:
        return False, "usuário sem vínculo ativo de Telegram"
    try:
        await enviar_mensagem(texto, chat_id=chat)
    except TelegramErro as exc:
        return False, f"chat {mascarar_chat(chat)}: {exc}"
    return True, f"enviado para chat {mascarar_chat(chat)}"


async def destinatarios_por_perfil(
    db: AsyncSession,
    filial_id: int | None,
    perfis: tuple[Perfil, ...] | list[Perfil],
) -> list[int]:
    """IDs de destinatários por perfil + filial (T-05).

    Usuários ATIVOS com vínculo ATIVO, dos perfis dados, na filial indicada
    (JOIN usuarios + vinculos_telegram). Se filial_id for None, não há filtro
    de filial — os chamadores de alerta sempre passam a filial explícita.
    """
    stmt = (
        select(Usuario.id)
        .join(VinculoTelegram, VinculoTelegram.usuario_id == Usuario.id)
        .where(
            Usuario.ativo.is_(True),
            VinculoTelegram.ativo.is_(True),
            Usuario.perfil.in_(list(perfis)),
        )
        .order_by(Usuario.id)
    )
    if filial_id is not None:
        stmt = stmt.where(Usuario.filial_id == filial_id)
    return list((await db.execute(stmt)).scalars())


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
