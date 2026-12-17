"""Adiciona coluna imagem_url em produtos (imagens geradas por IA / Nemotron)

Revision ID: e5f7a9b1c3d5
Revises: b4c6e8f0a2d4
Create Date: 2026-12-17 18:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5f7a9b1c3d5"
down_revision: Union[str, Sequence[str], None] = "b4c6e8f0a2d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("produtos", sa.Column("imagem_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("produtos", "imagem_url")
