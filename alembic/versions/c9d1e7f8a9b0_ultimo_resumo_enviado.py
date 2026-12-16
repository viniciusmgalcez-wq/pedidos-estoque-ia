"""ultimo_resumo_enviado em vinculos_telegram (controle diário do resumo — T-14)

Revision ID: c9d1e7f8a9b0
Revises: a3b5c7d9e1f2
Create Date: 2026-12-14 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9d1e7f8a9b0"
down_revision: Union[str, Sequence[str], None] = "a3b5c7d9e1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """T-14 (RF-10): data (UTC) do último resumo diário enviado a cada vínculo,
    para garantir no máximo UM envio por dia por vínculo."""
    op.add_column(
        "vinculos_telegram",
        sa.Column("ultimo_resumo_enviado", sa.Date(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("vinculos_telegram", "ultimo_resumo_enviado")
