from pydantic import BaseModel


class ClienteEntrada(BaseModel):
    nome: str
    documento: str
    email: str = ""
    telefone: str = ""


class ClienteAtualizacao(BaseModel):
    nome: str | None = None
    email: str | None = None
    telefone: str | None = None


class ClienteSaida(BaseModel):
    id: int
    nome: str
    documento: str
    email: str
    telefone: str

    model_config = {"from_attributes": True}
