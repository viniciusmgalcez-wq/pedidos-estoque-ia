from pydantic import BaseModel, EmailStr


class LoginEntrada(BaseModel):
    email: str
    senha: str


class TokenSaida(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UsuarioSaida(BaseModel):
    id: int
    nome: str
    email: str
    perfil: str
    ativo: bool

    model_config = {"from_attributes": True}


class UsuarioCriacao(BaseModel):
    nome: str
    email: EmailStr
    senha: str
    perfil: str  # admin | vendedor | estoquista
