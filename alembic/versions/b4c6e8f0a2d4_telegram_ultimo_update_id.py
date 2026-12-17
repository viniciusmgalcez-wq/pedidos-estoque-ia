"""telegram_ultimo_update_id em configuracoes_empresa (offset persistido do polling — T-R05)

Revision ID: b4c6e8f0a2d4
Revises: c9d1e7f8a9b0
Create Date: 2026-12-14 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4c6e8f0a2d4"
down_revision: Union[str, Sequence[str], None] = "c9d1e7f8a9b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """T-R05 (Achado 8): último update_id confirmado pelo polling do Telegram.

    Persistido na tabela singleton de configurações (id=1) — o offset do
    polling é global. No restart, o polling retoma deste offset em vez de
    depender só do cache em memória.
    """
    op.add_column(
        "configuracoes_empresa",
        sa.Column("telegram_ultimo_update_id", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("configuracoes_empresa", "telegram_ultimo_update_id")
