"""flags telegram na configuracao

Revision ID: d9b2e4f5a6c7
Revises: c8a1f2b3d4e5
Create Date: 2026-12-13 12:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d9b2e4f5a6c7"
down_revision: Union[str, Sequence[str], None] = "c8a1f2b3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "configuracoes_empresa",
        sa.Column("telegram_alertas_estoque", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "configuracoes_empresa",
        sa.Column("telegram_alertas_pedidos", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("configuracoes_empresa", "telegram_alertas_pedidos")
    op.drop_column("configuracoes_empresa", "telegram_alertas_estoque")
