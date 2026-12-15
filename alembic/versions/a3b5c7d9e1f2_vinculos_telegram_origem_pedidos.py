"""vinculos telegram e origem de pedidos

Revision ID: a3b5c7d9e1f2
Revises: f2a4b5c6d7e8
Create Date: 2026-12-13 14:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a3b5c7d9e1f2"
down_revision: Union[str, Sequence[str], None] = "f2a4b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vinculos_telegram",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("chat_id", sa.String(length=64), nullable=False),
        sa.Column("horario_resumo", sa.String(length=5), nullable=False, server_default="08:00"),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usuario_id", name="uq_vinculo_telegram_usuario"),
    )
    op.add_column("pedidos", sa.Column("origem", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column("pedidos", "origem")
    op.drop_table("vinculos_telegram")
