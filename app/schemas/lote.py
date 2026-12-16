"""Schemas da importação em lote de entradas de estoque."""

from pydantic import BaseModel


class ErroLinha(BaseModel):
    """Rejeição de uma linha do CSV, com número da linha e motivo."""

    linha: int
    motivo: str


class LoteEntradasRelatorio(BaseModel):
    """Relatório do processamento do lote (preview e confirmação)."""

    processadas: int
    validas: int
    gravadas: int = 0  # preview sempre 0 (não grava)
    rejeitadas: int
    erros: list[ErroLinha] = []


class PedidoLoteRelatorio(BaseModel):
    """Resultado de um pedido agrupado no lote de pedidos."""

    documento: str
    linha_inicial: int  # primeira linha do CSV deste pedido (1-based)
    linhas: int  # linhas válidas agrupadas neste pedido
    status: str  # "confirmado" | "rascunho"
    pedido_id: int | None = None
    motivo: str | None = None  # ex.: "estoque insuficiente em SKU-X"


class LotePedidosRelatorio(BaseModel):
    """Relatório da importação em lote de pedidos (preview e confirmação)."""

    formato: str  # descrição do formato aceito
    processadas: int
    validas: int
    rejeitadas: int
    confirmados: int = 0  # preview conta os que SERIAM confirmados
    rascunhos: int = 0  # preview conta os que SERIAM rascunho
    pedidos: list[PedidoLoteRelatorio] = []
    erros: list[ErroLinha] = []
