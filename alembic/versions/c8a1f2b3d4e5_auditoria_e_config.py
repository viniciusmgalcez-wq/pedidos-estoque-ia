"""auditoria e configuracoes empresa

Revision ID: c8a1f2b3d4e5
Revises: bf31a523d19d
Create Date: 2026-12-13 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8a1f2b3d4e5"
down_revision: Union[str, Sequence[str], None] = "bf31a523d19d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "auditoria_eventos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("acao", sa.String(length=80), nullable=False),
        sa.Column("recurso", sa.String(length=80), nullable=False),
        sa.Column("recurso_id", sa.Integer(), nullable=True),
        sa.Column("detalhe", sa.String(length=500), nullable=False),
        sa.Column("sucesso", sa.Boolean(), nullable=False),
        sa.Column("ip", sa.String(length=64), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "configuracoes_empresa",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empresa_nome", sa.String(length=160), nullable=False),
        sa.Column("unidade_nome", sa.String(length=120), nullable=False),
        sa.Column("alertas_estoque", sa.Boolean(), nullable=False),
        sa.Column("exigir_confirmacao_cancelamento", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        sa.text(
            "INSERT INTO configuracoes_empresa "
            "(id, empresa_nome, unidade_nome, alertas_estoque, exigir_confirmacao_cancelamento) "
            "VALUES (1, 'Pedidos & Estoque', 'Matriz', true, true)"
        )
    )


def downgrade() -> None:
    op.drop_table("configuracoes_empresa")
    op.drop_table("auditoria_eventos")
