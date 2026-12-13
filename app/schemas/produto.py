from datetime import datetime

from pydantic import BaseModel, field_validator


class ProdutoEntrada(BaseModel):
    sku: str
    nome: str
    preco_centavos: int
    estoque_atual: int = 0
    estoque_minimo: int = 0

    @field_validator("preco_centavos", "estoque_atual", "estoque_minimo")
    @classmethod
    def nao_negativo(cls, v: int) -> int:
        if v < 0:
            raise ValueError("não pode ser negativo")
        return v


class ProdutoAtualizacao(BaseModel):
    sku: str | None = None
    nome: str | None = None
    preco_centavos: int | None = None
    estoque_atual: int | None = None
    estoque_minimo: int | None = None
    ativo: bool | None = None


class ProdutoSaida(BaseModel):
    id: int
    sku: str
    nome: str
    preco_centavos: int
    estoque_atual: int
    estoque_minimo: int
    ativo: bool
    alerta_estoque: bool

    model_config = {"from_attributes": True}


class MovimentacaoEntrada(BaseModel):
    tipo: str  # entrada | saida | ajuste
    quantidade: int
    origem_tipo: str = "manual"
