from pydantic import BaseModel, Field


class ConfiguracaoSaida(BaseModel):
    empresa_nome: str
    unidade_nome: str
    alertas_estoque: bool
    exigir_confirmacao_cancelamento: bool
    telegram_alertas_estoque: bool
    telegram_alertas_pedidos: bool
    telegram_configurado: bool = False

    model_config = {"from_attributes": True}


class ConfiguracaoAtualizacao(BaseModel):
    empresa_nome: str | None = Field(default=None, min_length=1, max_length=160)
    unidade_nome: str | None = Field(default=None, min_length=1, max_length=120)
    alertas_estoque: bool | None = None
    exigir_confirmacao_cancelamento: bool | None = None
    telegram_alertas_estoque: bool | None = None
    telegram_alertas_pedidos: bool | None = None


class AuditoriaSaida(BaseModel):
    id: int
    acao: str
    recurso: str
    recurso_id: int | None
    detalhe: str
    sucesso: bool
    ip: str
    usuario_id: int | None
    created_at: object

    model_config = {"from_attributes": True}


class UsuarioAtualizacao(BaseModel):
    ativo: bool | None = None
    perfil: str | None = None
    nome: str | None = Field(default=None, min_length=1, max_length=120)
    senha: str | None = Field(default=None, min_length=8, max_length=128)
    filial_id: int | None = None
