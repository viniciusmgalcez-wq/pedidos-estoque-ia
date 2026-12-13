from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.auth import exige_perfil
from app.config import get_settings
from app.database import get_db
from app.mensageria import telegram
from app.models import ConfiguracaoEmpresa, Perfil, Usuario
from app.security import cliente_ip

router = APIRouter(prefix="/mensageria", tags=["mensageria"])


class TelegramStatus(BaseModel):
    configurado: bool
    chat_id_mascarado: str
    alertas_estoque_ativos: bool
    alertas_pedidos_ativos: bool


class TelegramTesteSaida(BaseModel):
    ok: bool
    detalhe: str


def _mascarar_chat(chat_id: str) -> str:
    chat_id = chat_id.strip()
    if len(chat_id) <= 4:
        return "****" if chat_id else ""
    return f"{chat_id[:2]}…{chat_id[-2:]}"


@router.get("/telegram/status", response_model=TelegramStatus)
async def status_telegram(
    _: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    cfg_env = get_settings()
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    return TelegramStatus(
        configurado=telegram.telegram_configurado(),
        chat_id_mascarado=_mascarar_chat(cfg_env.telegram_chat_id),
        alertas_estoque_ativos=bool(cfg.telegram_alertas_estoque) if cfg else True,
        alertas_pedidos_ativos=bool(cfg.telegram_alertas_pedidos) if cfg else False,
    )


@router.post("/telegram/teste", response_model=TelegramTesteSaida)
async def teste_telegram(
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    if not telegram.telegram_configurado():
        raise HTTPException(
            status_code=422,
            detail="Defina TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID no .env",
        )
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    texto = telegram.formatar_teste(
        cfg.empresa_nome if cfg else "Pedidos & Estoque",
        cfg.unidade_nome if cfg else "Matriz",
    )
    try:
        await telegram.enviar_mensagem(texto)
    except telegram.TelegramErro as exc:
        await auditoria.registrar(
            db,
            acao="telegram.teste",
            recurso="mensageria",
            detalhe=str(exc)[:200],
            sucesso=False,
            ip=cliente_ip(request),
            usuario_id=admin.id,
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    await auditoria.registrar(
        db,
        acao="telegram.teste",
        recurso="mensageria",
        detalhe="ok",
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return TelegramTesteSaida(ok=True, detalhe="Mensagem de teste enviada ao Telegram")
