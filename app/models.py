import enum
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Perfil(str, enum.Enum):
    admin = "admin"
    vendedor = "vendedor"
    estoquista = "estoquista"


class StatusPedido(str, enum.Enum):
    rascunho = "rascunho"
    confirmado = "confirmado"
    cancelado = "cancelado"


class TipoMovimentacao(str, enum.Enum):
    entrada = "entrada"
    saida = "saida"
    ajuste = "ajuste"


class Filial(Base):
    """Unidade operacional (matriz ou filial)."""

    __tablename__ = "filiais"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    nome: Mapped[str] = mapped_column(String(120))
    cidade: Mapped[str] = mapped_column(String(100), default="")
    uf: Mapped[str] = mapped_column(String(2), default="")
    endereco: Mapped[str] = mapped_column(String(200), default="")
    telefone: Mapped[str] = mapped_column(String(30), default="")
    email: Mapped[str] = mapped_column(String(180), default="")
    ativa: Mapped[bool] = mapped_column(Boolean, default=True)
    eh_matriz: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(180), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    perfil: Mapped[Perfil] = mapped_column(Enum(Perfil, name="perfil_enum"))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    filial_id: Mapped[int | None] = mapped_column(ForeignKey("filiais.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Produto(Base):
    __tablename__ = "produtos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True)
    nome: Mapped[str] = mapped_column(String(160))
    preco_centavos: Mapped[int] = mapped_column(Integer)
    estoque_atual: Mapped[int] = mapped_column(Integer, default=0)
    estoque_minimo: Mapped[int] = mapped_column(Integer, default=0)
    imagem_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Cliente(Base):
    __tablename__ = "clientes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(160))
    documento: Mapped[str] = mapped_column(String(20), unique=True)
    email: Mapped[str] = mapped_column(String(180), default="")
    telefone: Mapped[str] = mapped_column(String(30), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Pedido(Base):
    __tablename__ = "pedidos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"))
    vendedor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    filial_id: Mapped[int | None] = mapped_column(ForeignKey("filiais.id"), nullable=True)
    status: Mapped[StatusPedido] = mapped_column(
        Enum(StatusPedido, name="status_pedido_enum"), default=StatusPedido.rascunho
    )
    origem: Mapped[str | None] = mapped_column(String(40), nullable=True)
    total_centavos: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    itens: Mapped[list["ItemPedido"]] = relationship(back_populates="pedido", lazy="selectin")


class ItemPedido(Base):
    __tablename__ = "itens_pedido"
    __table_args__ = (UniqueConstraint("pedido_id", "produto_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"))
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"))
    quantidade: Mapped[int] = mapped_column(Integer)
    preco_unitario_centavos: Mapped[int] = mapped_column(Integer)

    pedido: Mapped[Pedido] = relationship(back_populates="itens")
    produto: Mapped[Produto] = relationship(lazy="selectin")


class EstoqueFilial(Base):
    """Saldo de um produto em uma filial (fonte de verdade do estoque)."""

    __tablename__ = "estoques_filial"
    __table_args__ = (UniqueConstraint("produto_id", "filial_id", name="uq_estoque_produto_filial"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"))
    filial_id: Mapped[int] = mapped_column(ForeignKey("filiais.id"))
    estoque_atual: Mapped[int] = mapped_column(Integer, default=0)
    estoque_minimo: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class MovimentacaoEstoque(Base):
    __tablename__ = "movimentacoes_estoque"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"))
    filial_id: Mapped[int | None] = mapped_column(ForeignKey("filiais.id"), nullable=True)
    tipo: Mapped[TipoMovimentacao] = mapped_column(Enum(TipoMovimentacao, name="tipo_mov_enum"))
    quantidade: Mapped[int] = mapped_column(Integer)
    saldo_apos: Mapped[int] = mapped_column(Integer)
    origem_tipo: Mapped[str] = mapped_column(String(40), default="manual")
    origem_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditoriaEvento(Base):
    """Trilha de auditoria corporativa (quem fez o quê)."""

    __tablename__ = "auditoria_eventos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    acao: Mapped[str] = mapped_column(String(80))
    recurso: Mapped[str] = mapped_column(String(80), default="")
    recurso_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detalhe: Mapped[str] = mapped_column(String(500), default="")
    sucesso: Mapped[bool] = mapped_column(Boolean, default=True)
    ip: Mapped[str] = mapped_column(String(64), default="")
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VinculoTelegram(Base):
    """Vínculo de um usuário com um chat do Telegram (1:1 por usuário)."""

    __tablename__ = "vinculos_telegram"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), unique=True)
    chat_id: Mapped[str] = mapped_column(String(64))
    horario_resumo: Mapped[str] = mapped_column(String(5), server_default="08:00")
    ativo: Mapped[bool] = mapped_column(Boolean, server_default="true")
    # T-14 (RF-10) + T-R06 (D4): data LOCAL do último resumo diário enviado —
    # garante no máximo 1 envio/dia no fuso do resumo (FUSO_RESUMO)
    ultimo_resumo_enviado: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    usuario: Mapped[Usuario] = relationship(lazy="selectin")


class ConfiguracaoEmpresa(Base):
    """Preferências da unidade (singleton lógico: id=1)."""

    __tablename__ = "configuracoes_empresa"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    empresa_nome: Mapped[str] = mapped_column(String(160), default="Pedidos & Estoque")
    unidade_nome: Mapped[str] = mapped_column(String(120), default="Matriz")
    alertas_estoque: Mapped[bool] = mapped_column(Boolean, default=True)
    exigir_confirmacao_cancelamento: Mapped[bool] = mapped_column(Boolean, default=True)
    telegram_alertas_estoque: Mapped[bool] = mapped_column(Boolean, default=True)
    telegram_alertas_pedidos: Mapped[bool] = mapped_column(Boolean, default=False)
    # T-R05 (Achado 8): último update_id confirmado pelo polling do Telegram —
    # no restart o polling retoma deste offset (idempotência além do cache em memória).
    telegram_ultimo_update_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
