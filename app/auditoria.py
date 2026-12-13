"""Registro de eventos de auditoria (não quebra o fluxo se falhar)."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditoriaEvento

log = logging.getLogger("auditoria")


async def registrar(
    db: AsyncSession,
    *,
    acao: str,
    recurso: str = "",
    recurso_id: int | None = None,
    detalhe: str = "",
    sucesso: bool = True,
    ip: str = "",
    usuario_id: int | None = None,
) -> None:
    try:
        db.add(
            AuditoriaEvento(
                acao=acao[:80],
                recurso=recurso[:80],
                recurso_id=recurso_id,
                detalhe=detalhe[:500],
                sucesso=sucesso,
                ip=ip[:64],
                usuario_id=usuario_id,
            )
        )
        await db.commit()
    except Exception:
        log.exception("Falha ao gravar auditoria acao=%s", acao)
        try:
            await db.rollback()
        except Exception:
            pass
