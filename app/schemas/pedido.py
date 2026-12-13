from datetime import datetime

from pydantic import BaseModel, field_validator


class ItemPedidoEntrada(BaseModel):
    produto_id: int
    quantidade: int

    @field_validator("quantidade")
    @classmethod
    def positiva(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("quantidade deve ser positiva")
        return v


class PedidoEntrada(BaseModel):
    cliente_id: int
    filial_id: int | None = None
    itens: list[ItemPedidoEntrada]

    @field_validator("itens")
    @classmethod
    def nao_vazio(cls, v: list[ItemPedidoEntrada]) -> list[ItemPedidoEntrada]:
        if not v:
            raise ValueError("pedido precisa de pelo menos um item")
        return v


class ItemPedidoSaida(BaseModel):
    id: int
    produto_id: int
    sku: str = ""
    nome: str = ""
    quantidade: int
    preco_unitario_centavos: int

    model_config = {"from_attributes": True}


class PedidoSaida(BaseModel):
    id: int
    cliente_id: int
    vendedor_id: int
    filial_id: int | None = None
    status: str
    total_centavos: int
    created_at: datetime
    confirmed_at: datetime | None
    itens: list[ItemPedidoSaida]

    model_config = {"from_attributes": True}
