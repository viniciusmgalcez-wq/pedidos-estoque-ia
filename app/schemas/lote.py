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
