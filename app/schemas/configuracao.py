from datetime import datetime

from pydantic import BaseModel, Field


HORARIO_RESUMO_REGEX = r"^([01]\d|2[0-3]):[0-5]\d$"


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


class VinculoTelegramSaida(BaseModel):
    """Vínculo de chat do usuário — chat_id sempre mascarado (constitution nº 6)."""

    id: int
    usuario_id: int
    usuario_nome: str = ""
    chat_id_mascarado: str
    horario_resumo: str
    ativo: bool
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class VinculoTelegramCriacao(BaseModel):
    """Criação de vínculo por um admin (usuário alvo + chat)."""

    usuario_id: int
    chat_id: str = Field(min_length=1, max_length=64)


class VinculoTelegramProprioCriacao(BaseModel):
    """Criação do vínculo do próprio usuário logado."""

    chat_id: str = Field(min_length=1, max_length=64)


class VinculoTelegramCriadoSaida(VinculoTelegramSaida):
    """Resposta da criação — inclui o resultado do teste de envio disparado na hora."""

    teste_enviado: bool
    teste_detalhe: str = ""


class VinculoHorarioAtualizacao(BaseModel):
    horario_resumo: str = Field(pattern=HORARIO_RESUMO_REGEX)
