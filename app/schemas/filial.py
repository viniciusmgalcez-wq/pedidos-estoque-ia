from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class FilialEntrada(BaseModel):
    codigo: str = Field(min_length=2, max_length=20)
    nome: str = Field(min_length=1, max_length=120)
    cidade: str = Field(default="", max_length=100)
    uf: str = Field(default="", max_length=2)
    endereco: str = Field(default="", max_length=200)
    telefone: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=180)
    ativa: bool = True
    eh_matriz: bool = False

    @field_validator("codigo")
    @classmethod
    def codigo_limpo(cls, v: str) -> str:
        limpo = v.strip().upper().replace(" ", "")
        if not limpo.isalnum():
            raise ValueError("código deve ser alfanumérico")
        return limpo

    @field_validator("uf")
    @classmethod
    def uf_ok(cls, v: str) -> str:
        v = v.strip().upper()
        if v and len(v) != 2:
            raise ValueError("UF deve ter 2 letras")
        return v

    @field_validator("email")
    @classmethod
    def email_opcional(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            return ""
        if "@" not in v or "." not in v.rsplit("@", 1)[-1]:
            raise ValueError("e-mail inválido")
        return v.lower()


class FilialAtualizacao(BaseModel):
    codigo: str | None = Field(default=None, min_length=2, max_length=20)
    nome: str | None = Field(default=None, min_length=1, max_length=120)
    cidade: str | None = Field(default=None, max_length=100)
    uf: str | None = Field(default=None, max_length=2)
    endereco: str | None = Field(default=None, max_length=200)
    telefone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=180)
    ativa: bool | None = None
    eh_matriz: bool | None = None

    @field_validator("codigo")
    @classmethod
    def codigo_limpo(cls, v: str | None) -> str | None:
        if v is None:
            return v
        limpo = v.strip().upper().replace(" ", "")
        if not limpo.isalnum():
            raise ValueError("código deve ser alfanumérico")
        return limpo

    @field_validator("uf")
    @classmethod
    def uf_ok(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip().upper()
        if v and len(v) != 2:
            raise ValueError("UF deve ter 2 letras")
        return v


class FilialSaida(BaseModel):
    id: int
    codigo: str
    nome: str
    cidade: str
    uf: str
    endereco: str
    telefone: str
    email: str
    ativa: bool
    eh_matriz: bool
    created_at: datetime | None = None

    model_config = {"from_attributes": True}
