from datetime import datetime

from pydantic import BaseModel


class DashboardResumo(BaseModel):
    total_produtos: int
    produtos_alerta: int
    total_clientes: int
    pedidos_confirmados: int
    pedidos_rascunho: int
    faturamento_centavos: int


class SeriePonto(BaseModel):
    label: str
    valor: int
    extra: int = 0


class SerieSaida(BaseModel):
    tipo: str
    pontos: list[SeriePonto]


class MovimentacaoSaida(BaseModel):
    id: int
    produto_id: int
    filial_id: int | None = None
    tipo: str
    quantidade: int
    saldo_apos: int
    origem_tipo: str
    origem_id: int | None
    usuario_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
