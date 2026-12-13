"""estoques por filial

Revision ID: f2a4b5c6d7e8
Revises: e1c3d4a5b6c7
Create Date: 2026-12-13 13:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a4b5c6d7e8"
down_revision: Union[str, Sequence[str], None] = "e1c3d4a5b6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "estoques_filial",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("produto_id", sa.Integer(), nullable=False),
        sa.Column("filial_id", sa.Integer(), nullable=False),
        sa.Column("estoque_atual", sa.Integer(), nullable=False),
        sa.Column("estoque_minimo", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["filial_id"], ["filiais.id"]),
        sa.ForeignKeyConstraint(["produto_id"], ["produtos.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("produto_id", "filial_id", name="uq_estoque_produto_filial"),
    )

    # Matriz herda o saldo atual do produto; outras filiais começam zeradas
    op.execute(
        sa.text(
            """
            INSERT INTO estoques_filial (produto_id, filial_id, estoque_atual, estoque_minimo)
            SELECT p.id, f.id,
                   CASE WHEN f.eh_matriz THEN p.estoque_atual ELSE 0 END,
                   p.estoque_minimo
            FROM produtos p
            CROSS JOIN filiais f
            """
        )
    )

    op.add_column("movimentacoes_estoque", sa.Column("filial_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_movimentacoes_filial",
        "movimentacoes_estoque",
        "filiais",
        ["filial_id"],
        ["id"],
    )
    op.execute(
        sa.text(
            """
            UPDATE movimentacoes_estoque
            SET filial_id = (SELECT id FROM filiais WHERE eh_matriz LIMIT 1)
            WHERE filial_id IS NULL
            """
        )
    )


def downgrade() -> None:
    op.drop_constraint("fk_movimentacoes_filial", "movimentacoes_estoque", type_="foreignkey")
    op.drop_column("movimentacoes_estoque", "filial_id")
    op.drop_table("estoques_filial")
