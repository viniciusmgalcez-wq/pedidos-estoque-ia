from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.auth import exige_perfil
from app.config import get_settings
from app.database import get_db
from app.filiais_svc import garantir_matriz
from app.mensageria import reposicao, telegram
from app.models import ConfiguracaoEmpresa, Filial, Perfil, Usuario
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
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    cfg_env = get_settings()
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    # T-R01: o envio é por vínculo — sem chat global, o status mostra o chat
    # (mascarado) do vínculo ativo do próprio admin.
    chat_global = cfg_env.telegram_chat_id.strip()
    chat_exibicao = chat_global or (await telegram.chat_de_usuario(db, admin.id) or "")
    return TelegramStatus(
        configurado=telegram.telegram_configurado(),
        chat_id_mascarado=_mascarar_chat(chat_exibicao),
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
            detail="Defina TELEGRAM_BOT_TOKEN no .env",
        )
    # T-R01: envio por vínculo — usa o chat do vínculo ativo do admin; o chat
    # global do env vale apenas como fallback (legado pré-migração).
    chat = await telegram.chat_de_usuario(db, admin.id) or get_settings().telegram_chat_id.strip()
    if not chat:
        raise HTTPException(
            status_code=422,
            detail="Nenhum vínculo ativo de Telegram para o admin e TELEGRAM_CHAT_ID não definido",
        )
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    texto = telegram.formatar_teste(
        cfg.empresa_nome if cfg else "Pedidos & Estoque",
        cfg.unidade_nome if cfg else "Matriz",
    )
    try:
        await telegram.enviar_mensagem(texto, chat_id=chat)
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


# --- T-R04 (Achado 4, RF-07 emendado): sugestões de reposição (SOMENTE LEITURA) ---


class SugestaoReposicao(BaseModel):
    """Uma sugestão de reposição da filial (cálculo de reposicao.py)."""

    produto_id: int
    produto: str
    sku: str
    filial_id: int
    filial: str
    estoque_atual: int
    minimo: int
    consumo_medio: float
    cobertura_dias: float | None
    sugerido: int
    urgencia: str


class SugestoesReposicao(BaseModel):
    filial_id: int
    filial: str
    sugestoes: list[SugestaoReposicao]


async def _filial_do_usuario(
    db: AsyncSession,
    filial_id: int | None,
    x_filial_id: int | None,
    usuario: Usuario,
) -> Filial:
    """Mesma resolução de contexto de filial dos outros routers
    (produtos.py/lote.py): parâmetro → header → filial do usuário → matriz."""
    matriz = await garantir_matriz(db)
    escolhida = filial_id or x_filial_id or usuario.filial_id or matriz.id
    filial = await db.get(Filial, escolhida)
    if filial is None or not filial.ativa:
        raise HTTPException(status_code=404, detail="Filial não encontrada ou inativa")
    return filial


@router.get("/reposicao/sugestoes", response_model=SugestoesReposicao)
async def sugestoes_reposicao(
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
) -> SugestoesReposicao:
    """Lista as sugestões de reposição da filial (RF-07 emendado).

    Somente leitura: reaproveita `reposicao.sugerir_reposicao` (cálculo por
    regras, sem LLM). Escopo por filial seguindo o padrão dos routers;
    permissão admin/estoquista (constitution nº 2).
    """
    filial = await _filial_do_usuario(db, filial_id, x_filial_id, usuario)
    brutas = await reposicao.sugerir_reposicao(db, filial.id)
    return SugestoesReposicao(
        filial_id=filial.id,
        filial=filial.nome,
        sugestoes=[
            SugestaoReposicao(
                filial_id=filial.id,
                filial=filial.nome,
                **bruta,
            )
            for bruta in brutas
        ],
    )
