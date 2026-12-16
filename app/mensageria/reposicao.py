"""Sugestão de reposição de estoque — T-09 (RF-07).

Cálculo POR REGRAS, sem LLM (RNF-01): para cada produto com
`estoques_filial.estoque_atual <= estoque_minimo` na filial informada,
o consumo médio diário vem das movimentações de SAÍDA dos últimos 60
dias (por produto + filial), divididas por 60.

- Sem saídas na janela → consumo 0 e SEM sugestão: o produto aparece
  apenas listado como estoque baixo (`sugerido = 0`,
  `cobertura_dias = None`);
- Alvo de reposição = consumo_médio × 14 dias − estoque_atual,
  mínimo 1, arredondado para cima;
- Urgência: "critico" quando estoque 0 OU cobertura < 7 dias
  (cobertura = estoque_atual / consumo_médio); senão "atencao".

`garantir_cliente_reposicao(db)` cria o cliente especial
"FORNECEDOR - REPOSIÇÃO" (documento 00000000000000) uma única vez —
usado pela T-10 ao confirmar a reposição como pedido (idempotente).

A fonte de verdade do estoque é `estoques_filial` (constitution nº 4);
o cálculo de sugestão é somente SELECT.
"""

from __future__ import annotations

import math
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.mensageria.resumo import agora_utc
from app.models import Cliente, EstoqueFilial, MovimentacaoEstoque, Produto, TipoMovimentacao

JANELA_DIAS = 60  # janela de consumo (saídas dos últimos 60 dias)
DIAS_COBERTURA_ALVO = 14  # alvo de reposição: 14 dias de cobertura
LIMITE_COBERTURA_CRITICO = 7.0  # cobertura < 7 dias → crítico

CLIENTE_REPOSICAO_NOME = "FORNECEDOR - REPOSIÇÃO"
CLIENTE_REPOSICAO_DOCUMENTO = "00000000000000"


async def sugerir_reposicao(db: AsyncSession, filial_id: int) -> list[dict]:
    """Lista sugestões de reposição da filial (somente SELECT).

    Retorna dicts {produto_id, produto, sku, estoque_atual, minimo,
    consumo_medio, cobertura_dias, sugerido, urgencia} ordenados por
    urgência (críticos primeiro), depois por SKU.
    """
    limite = agora_utc() - timedelta(days=JANELA_DIAS)

    estoques = (
        await db.execute(
            select(EstoqueFilial, Produto)
            .join(Produto, Produto.id == EstoqueFilial.produto_id)
            .where(
                EstoqueFilial.filial_id == filial_id,
                EstoqueFilial.estoque_atual <= EstoqueFilial.estoque_minimo,
                Produto.ativo.is_(True),
            )
            .order_by(Produto.sku)
        )
    ).all()

    if not estoques:
        return []

    # consumo (soma das saídas) por produto na janela, em UMA query
    linhas = (
        await db.execute(
            select(
                MovimentacaoEstoque.produto_id,
                func.coalesce(func.sum(MovimentacaoEstoque.quantidade), 0),
            )
            .where(
                MovimentacaoEstoque.filial_id == filial_id,
                MovimentacaoEstoque.tipo == TipoMovimentacao.saida,
                MovimentacaoEstoque.created_at >= limite,
                MovimentacaoEstoque.produto_id.in_([e.produto_id for e, _ in estoques]),
            )
            .group_by(MovimentacaoEstoque.produto_id)
        )
    ).all()
    saidas_por_produto: dict[int, float] = {produto_id: float(total) for produto_id, total in linhas}

    sugestoes: list[dict] = []
    for estoque, produto in estoques:
        consumo = saidas_por_produto.get(estoque.produto_id, 0.0) / JANELA_DIAS
        estoque_atual = estoque.estoque_atual

        if consumo > 0:
            cobertura = estoque_atual / consumo
            sugerido = max(1, math.ceil(consumo * DIAS_COBERTURA_ALVO - estoque_atual))
        else:
            # sem saídas na janela: sem sugestão, apenas listado como estoque baixo
            cobertura = None
            sugerido = 0

        urgencia = (
            "critico"
            if estoque_atual <= 0
            or (cobertura is not None and cobertura < LIMITE_COBERTURA_CRITICO)
            else "atencao"
        )
        sugestoes.append(
            {
                "produto_id": produto.id,
                "produto": produto.nome,
                "sku": produto.sku,
                "estoque_atual": estoque_atual,
                "minimo": estoque.estoque_minimo,
                "consumo_medio": consumo,
                "cobertura_dias": cobertura,
                "sugerido": sugerido,
                "urgencia": urgencia,
            }
        )

    # críticos primeiro, depois SKU (ordem estável para o comando numerado)
    sugestoes.sort(key=lambda s: (s["urgencia"] != "critico", s["sku"]))
    return sugestoes


async def garantir_cliente_reposicao(db: AsyncSession) -> Cliente:
    """Cria o cliente especial de reposição uma única vez (idempotente).

    Consulta por documento (unique); em corrida, recua com rollback e
    relê o registro já criado.
    """
    existente = await db.scalar(
        select(Cliente).where(Cliente.documento == CLIENTE_REPOSICAO_DOCUMENTO)
    )
    if existente is not None:
        return existente

    cliente = Cliente(nome=CLIENTE_REPOSICAO_NOME, documento=CLIENTE_REPOSICAO_DOCUMENTO)
    db.add(cliente)
    try:
        await db.flush()
        return cliente
    except Exception:
        # corrida: outro fluxo criou primeiro → relê o existente
        await db.rollback()
        existente = await db.scalar(
            select(Cliente).where(Cliente.documento == CLIENTE_REPOSICAO_DOCUMENTO)
        )
        if existente is None:
            raise
        return existente
