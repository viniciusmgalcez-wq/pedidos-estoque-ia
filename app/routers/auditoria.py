from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import exige_perfil
from app.database import get_db
from app.models import AuditoriaEvento, Perfil, Usuario
from app.schemas.configuracao import AuditoriaSaida

router = APIRouter(prefix="/auditoria", tags=["auditoria"])


@router.get("", response_model=list[AuditoriaSaida])
async def listar(
    limite: int = Query(default=50, ge=1, le=200),
    _: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(AuditoriaEvento)
        .order_by(AuditoriaEvento.created_at.desc(), AuditoriaEvento.id.desc())
        .limit(limite)
    )
    return (await db.execute(stmt)).scalars().all()
