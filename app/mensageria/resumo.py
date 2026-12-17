"""Resumo diário do Telegram por perfil — T-14 (RF-10).

Geração de texto POR REGRAS, sem LLM (RNF-01): toda consulta é SQL
determinística e a formatação é template puro.

Conteúdo por perfil/filial do usuário:
- estoquista/admin → alertas ativos da filial (estoques_filial com
  estoque_atual <= estoque_minimo) + movimentações do dia;
- vendedor → pedidos do dia (criados/confirmados) + rascunhos próprios;
- admin recebe também contadores gerais da filial.

Envio: enviar_resumos(db) compara horario_resumo (HH:MM) de cada vínculo
ativo com a hora atual no FUSO DO RESUMO (FUSO_RESUMO, padrão
America/Sao_Paulo — decisão D4: horário configurado pelo usuário é horário
local de operação) e envia NO MÁXIMO UMA vez por dia LOCAL (controle:
vinculos_telegram.ultimo_resumo_enviado guarda a DATA LOCAL do último
envio, migration c9d1e7f8a9b0). Falha de envio NÃO marca o dia — o
próximo ciclo tenta de novo (constitution nº 7: degradar, não quebrar).

Agendador: task asyncio "roda a cada minuto" chamando enviar_resumos,
iniciada no lifespan (app/main.py). Kill switch REUTILIZADO:
TELEGRAM_POLLING_DISABLED=1 desativa o polling (T-06) E este agendador —
uma única env desliga todas as tasks de fundo do Telegram.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    Cliente,
    EstoqueFilial,
    Filial,
    MovimentacaoEstoque,
    Pedido,
    Perfil,
    Produto,
    StatusPedido,
    Usuario,
    VinculoTelegram,
)
from app.mensageria.telegram import TelegramErro, escapar_html, enviar_mensagem, mascarar_chat

log = logging.getLogger("mensageria.resumo")

INTERVALO_AGENDADOR_S = 60  # roda a cada minuto

# T-R06 (decisão D4): fuso do resumo diário — horário configurado pelo usuário
# é horário LOCAL de operação. Definido UMA vez no módulo; override via env
# FUSO_RESUMO (nome válido para zoneinfo, ex.: "UTC").
FUSO_RESUMO = ZoneInfo(os.environ.get("FUSO_RESUMO", "America/Sao_Paulo"))

_task: asyncio.Task | None = None


# --- tempo (isolado para permitir testes determinísticos) -------------------


def agora_utc() -> datetime:
    """Agora em UTC (testes podem sobrescrever este ponto único)."""
    return datetime.now(timezone.utc)


def agora_local() -> datetime:
    """Agora no fuso do resumo (FUSO_RESUMO) — T-R06 (decisão D4)."""
    return agora_utc().astimezone(FUSO_RESUMO)


def _hoje_local() -> date:
    """Hoje no fuso do resumo — data gravada em ultimo_resumo_enviado."""
    return agora_local().date()


def _inicio_dia_utc() -> datetime:
    return agora_utc().replace(hour=0, minute=0, second=0, microsecond=0)


def _agora_hhmm() -> str:
    """Hora atual HH:MM no fuso do resumo (comparada com horario_resumo)."""
    return agora_local().strftime("%H:%M")


def _dinheiro(centavos: int) -> str:
    """Formata centavos como R$ 1.234,56 (sem locale externo)."""
    negativo = centavos < 0
    centavos = abs(centavos)
    reais, resto = divmod(centavos, 100)
    return f"{'-' if negativo else ''}R$ {reais:,}".replace(",", ".") + f",{resto:02d}"


# --- gerar_resumo -----------------------------------------------------------


async def _alertas_estoque(db: AsyncSession, filial_id: int) -> list[tuple[Produto, EstoqueFilial]]:
    stmt = (
        select(Produto, EstoqueFilial)
        .join(EstoqueFilial, EstoqueFilial.produto_id == Produto.id)
        .where(
            EstoqueFilial.filial_id == filial_id,
            Produto.ativo.is_(True),
            EstoqueFilial.estoque_atual <= EstoqueFilial.estoque_minimo,
        )
        .order_by(EstoqueFilial.estoque_atual, Produto.sku)
        .limit(15)
    )
    return list((await db.execute(stmt)).all())


async def _movimentacoes_do_dia(db: AsyncSession, filial_id: int) -> list[tuple[MovimentacaoEstoque, Produto]]:
    stmt = (
        select(MovimentacaoEstoque, Produto)
        .join(Produto, Produto.id == MovimentacaoEstoque.produto_id)
        .where(
            MovimentacaoEstoque.filial_id == filial_id,
            MovimentacaoEstoque.created_at >= _inicio_dia_utc(),
        )
        .order_by(MovimentacaoEstoque.id.desc())
        .limit(10)
    )
    return list((await db.execute(stmt)).all())


async def _pedidos_do_vendedor(db: AsyncSession, usuario_id: int, *, so_hoje: bool) -> list[tuple[Pedido, str]]:
    """(pedido, nome_do_cliente) do vendedor; so_hoje=True filtra created_at >= início do dia UTC."""
    stmt = (
        select(Pedido, Cliente.nome)
        .join(Cliente, Cliente.id == Pedido.cliente_id)
        .where(Pedido.vendedor_id == usuario_id)
        .order_by(Pedido.id.desc())
        .limit(15)
    )
    if so_hoje:
        stmt = stmt.where(Pedido.created_at >= _inicio_dia_utc())
    return list((await db.execute(stmt)).all())


def _linhas_alertas(pares: list[tuple[Produto, EstoqueFilial]]) -> list[str]:
    if not pares:
        return ["✅ Estoque da filial sem alertas ativos."]
    linhas = [f"⚠️ <b>Alertas de estoque</b> ({len(pares)}):"]
    for produto, estoque in pares:
        linhas.append(
            f"• {escapar_html(produto.sku)} — {escapar_html(produto.nome)}: "
            f"{estoque.estoque_atual}/{estoque.estoque_minimo}"
        )
    return linhas


def _linhas_movimentacoes(pares: list[tuple[MovimentacaoEstoque, Produto]]) -> list[str]:
    if not pares:
        return ["🔁 <b>Movimentações de hoje</b>: nenhuma."]
    linhas = [f"🔁 <b>Movimentações de hoje</b> ({len(pares)}):"]
    for mov, produto in pares:
        linhas.append(
            f"• {mov.tipo.value} {escapar_html(produto.sku)} × {mov.quantidade} un "
            f"(saldo {mov.saldo_apos})"
        )
    return linhas


def _linhas_pedidos_vendedor(
    pedidos_hoje: list[tuple[Pedido, str]],
    rascunhos: list[tuple[Pedido, str]],
) -> list[str]:
    confirmados = [p for p, _ in pedidos_hoje if p.status == StatusPedido.confirmado]
    rascunhos_hoje = [p for p, _ in pedidos_hoje if p.status == StatusPedido.rascunho]
    total_hoje = sum(p.total_centavos for p, _ in pedidos_hoje)
    linhas = [
        f"🧾 <b>Meus pedidos de hoje</b>: {len(pedidos_hoje)} "
        f"({len(confirmados)} confirmado(s), {len(rascunhos_hoje)} em rascunho) · total {_dinheiro(total_hoje)}"
    ]
    for pedido, cliente_nome in pedidos_hoje[:8]:
        linhas.append(
            f"• #{pedido.id} {escapar_html(cliente_nome)} — {pedido.status.value} — {_dinheiro(pedido.total_centavos)}"
        )
    if rascunhos:
        linhas.append(f"📝 <b>Rascunhos próprios em aberto</b> ({len(rascunhos)}):")
        for pedido, cliente_nome in rascunhos[:8]:
            linhas.append(
                f"• #{pedido.id} {escapar_html(cliente_nome)} — {_dinheiro(pedido.total_centavos)}"
            )
    return linhas


async def _linhas_contadores_admin(db: AsyncSession, filial_id: int) -> list[str]:
    """Contadores gerais da filial (seção exclusiva do admin)."""
    from sqlalchemy import func

    inicio = _inicio_dia_utc()

    async def _conta(stmt) -> int:
        return int((await db.execute(stmt)).scalar_one())

    produtos = await _conta(
        select(func.count())
        .select_from(EstoqueFilial)
        .where(EstoqueFilial.filial_id == filial_id)
    )
    em_alerta = await _conta(
        select(func.count())
        .select_from(EstoqueFilial)
        .where(
            EstoqueFilial.filial_id == filial_id,
            EstoqueFilial.estoque_atual <= EstoqueFilial.estoque_minimo,
        )
    )
    pedidos_hoje = await _conta(
        select(func.count())
        .select_from(Pedido)
        .where(Pedido.filial_id == filial_id, Pedido.created_at >= inicio)
    )
    rascunhos = await _conta(
        select(func.count())
        .select_from(Pedido)
        .where(Pedido.filial_id == filial_id, Pedido.status == StatusPedido.rascunho)
    )
    movs_hoje = await _conta(
        select(func.count())
        .select_from(MovimentacaoEstoque)
        .where(MovimentacaoEstoque.filial_id == filial_id, MovimentacaoEstoque.created_at >= inicio)
    )
    clientes = await _conta(select(func.count()).select_from(Cliente))
    return [
        "📊 <b>Visão geral da filial</b>:",
        f"• produtos controlados: {produtos} ({em_alerta} em alerta)",
        f"• pedidos hoje: {pedidos_hoje} · rascunhos em aberto: {rascunhos}",
        f"• movimentações hoje: {movs_hoje} · clientes cadastrados: {clientes}",
    ]


async def gerar_resumo(db: AsyncSession, usuario: Usuario) -> str:
    """Constrói o texto do resumo diário por regras (SEM LLM — RNF-01),
    conforme perfil e filial do usuário."""
    filial_nome = "—"
    if usuario.filial_id is not None:
        filial = await db.get(Filial, usuario.filial_id)
        filial_nome = filial.nome if filial is not None else "—"

    linhas: list[str] = [
        f"📋 <b>Resumo diário</b> — {escapar_html(usuario.nome)} "
        f"({usuario.perfil.value}) · {escapar_html(filial_nome)}",
        "",
    ]

    if usuario.perfil in (Perfil.admin, Perfil.estoquista):
        if usuario.filial_id is not None:
            linhas += _linhas_alertas(await _alertas_estoque(db, usuario.filial_id))
            linhas += _linhas_movimentacoes(await _movimentacoes_do_dia(db, usuario.filial_id))

    if usuario.perfil == Perfil.vendedor:
        pedidos_hoje = await _pedidos_do_vendedor(db, usuario.id, so_hoje=True)
        rascunhos = await _pedidos_do_vendedor(db, usuario.id, so_hoje=False)
        rascunhos = [(p, nome) for p, nome in rascunhos if p.status == StatusPedido.rascunho]
        linhas += _linhas_pedidos_vendedor(pedidos_hoje, rascunhos)

    if usuario.perfil == Perfil.admin and usuario.filial_id is not None:
        linhas.append("")
        linhas += await _linhas_contadores_admin(db, usuario.filial_id)

    return "\n".join(linhas)


# --- enviar_resumos (controle diário) ---------------------------------------


async def enviar_resumos(db: AsyncSession) -> int:
    """Envia o resumo de cada vínculo ativo cujo horário venceu, UMA vez por dia LOCAL.

    O horario_resumo (HH:MM) é interpretado no FUSO_RESUMO (padrão
    America/Sao_Paulo — decisão D4) e o controle diário usa a data LOCAL:
    ultimo_resumo_enviado = hoje no fuso do resumo. Retorna quantos resumos
    foram efetivamente enviados. Falha de envio não marca o dia (retry no
    próximo ciclo); sucesso marca vinculos_telegram.ultimo_resumo_enviado.
    """
    hoje = _hoje_local()
    agora = _agora_hhmm()

    stmt = (
        select(VinculoTelegram)
        .join(Usuario, Usuario.id == VinculoTelegram.usuario_id)
        .where(VinculoTelegram.ativo.is_(True), Usuario.ativo.is_(True))
        .order_by(VinculoTelegram.id)
    )
    vinculos = list((await db.execute(stmt)).scalars().all())

    enviados = 0
    for vinculo in vinculos:
        if vinculo.ultimo_resumo_enviado == hoje:
            continue  # já enviou hoje (controle diário)
        horario = (vinculo.horario_resumo or "08:00").strip()
        if horario > agora:
            continue  # horário ainda não venceu hoje
        usuario = vinculo.usuario
        if usuario is None or not usuario.ativo:
            continue

        texto = await gerar_resumo(db, usuario)
        try:
            await enviar_mensagem(texto, chat_id=vinculo.chat_id)
        except TelegramErro as exc:
            log.warning(
                "resumo diário não enviado (tenta de novo no próximo ciclo): "
                "usuario_id=%s chat=%s: %s",
                vinculo.usuario_id,
                mascarar_chat(vinculo.chat_id),
                exc,
            )
            continue

        vinculo.ultimo_resumo_enviado = hoje
        await auditoria.registrar(
            db,
            acao="telegram.resumo_diario",
            recurso="vinculos_telegram",
            recurso_id=vinculo.id,
            detalhe=(
                f"usuario_id={vinculo.usuario_id} chat={mascarar_chat(vinculo.chat_id)} "
                f"horario={horario}"
            ),
        )
        enviados += 1

    if enviados:
        await db.commit()
    return enviados


# --- agendador (lifespan) ----------------------------------------------------


async def _loop_agendador(
    intervalo_s: float = INTERVALO_AGENDADOR_S,
    fabrica_db=SessionLocal,
) -> None:
    """Task de fundo: chama enviar_resumos a cada `intervalo_s` (padrão: 1 minuto).

    Dorme PRIMEIRO para não executar trabalho no teste do lifespan. Nunca
    levanta: erros são logados e o ciclo continua (constitution nº 7).
    """
    while True:
        await asyncio.sleep(intervalo_s)
        try:
            async with fabrica_db() as db:
                n = await enviar_resumos(db)
                if n:
                    log.info("resumos diários enviados: %d", n)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — degrada, não quebra
            log.exception("falha no ciclo do agendador de resumos")


def iniciar_agendador() -> asyncio.Task | None:
    """Cria a task do agendador (a partir do lifespan do app).

    Kill switch reutilizado: TELEGRAM_POLLING_DISABLED=1 também desativa
    este agendador (uma env desliga todo o trabalho de fundo do Telegram).
    """
    global _task
    if get_settings().telegram_polling_disabled:
        log.info("agendador de resumos não iniciado: TELEGRAM_POLLING_DISABLED=1")
        return None
    if _task is not None and not _task.done():
        return _task  # já rodando
    _task = asyncio.get_running_loop().create_task(_loop_agendador())
    log.info("agendador de resumos diários iniciado (a cada %ds)", INTERVALO_AGENDADOR_S)
    return _task


async def parar_agendador(task: asyncio.Task | None = None) -> None:
    """Cancela a task do agendador com shutdown limpo (chamado no lifespan)."""
    global _task
    task = task if task is not None else _task
    _task = None
    if task is None or task.done():
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
