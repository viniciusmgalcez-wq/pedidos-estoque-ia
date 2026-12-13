from pydantic import BaseModel, Field


class ClienteEntrada(BaseModel):
    nome: str = Field(min_length=1, max_length=160)
    documento: str = Field(min_length=1, max_length=20)
    email: str = Field(default="", max_length=180)
    telefone: str = Field(default="", max_length=30)


class ClienteAtualizacao(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=160)
    email: str | None = Field(default=None, max_length=180)
    telefone: str | None = Field(default=None, max_length=30)


class ClienteSaida(BaseModel):
    id: int
    nome: str
    documento: str
    email: str
    telefone: str

    model_config = {"from_attributes": True}
