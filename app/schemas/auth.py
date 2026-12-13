from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class LoginEntrada(BaseModel):
    email: str = Field(min_length=3, max_length=180)
    senha: str = Field(min_length=1, max_length=128)


class TokenSaida(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UsuarioSaida(BaseModel):
    id: int
    nome: str
    email: str
    perfil: str
    ativo: bool
    filial_id: int | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class UsuarioCriacao(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    email: EmailStr
    senha: str = Field(min_length=8, max_length=128)
    perfil: str  # admin | vendedor | estoquista
    filial_id: int | None = None


class AlterarSenhaEntrada(BaseModel):
    senha_atual: str = Field(min_length=1, max_length=128)
    senha_nova: str = Field(min_length=8, max_length=128)
