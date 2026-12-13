"""tabela filiais e vinculos

Revision ID: e1c3d4a5b6c7
Revises: d9b2e4f5a6c7
Create Date: 2026-12-13 13:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e1c3d4a5b6c7"
down_revision: Union[str, Sequence[str], None] = "d9b2e4f5a6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "filiais",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("nome", sa.String(length=120), nullable=False),
        sa.Column("cidade", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("uf", sa.String(length=2), nullable=False, server_default=""),
        sa.Column("endereco", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("telefone", sa.String(length=30), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=180), nullable=False, server_default=""),
        sa.Column("ativa", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("eh_matriz", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )

    conn = op.get_bind()
    nome = conn.execute(sa.text("SELECT unidade_nome FROM configuracoes_empresa WHERE id = 1")).scalar()
    conn.execute(
        sa.text(
            "INSERT INTO filiais (codigo, nome, cidade, uf, endereco, telefone, email, ativa, eh_matriz) "
            "VALUES ('MAT', :nome, '', '', '', '', '', true, true)"
        ),
        {"nome": nome or "Matriz"},
    )

    op.add_column("usuarios", sa.Column("filial_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_usuarios_filial", "usuarios", "filiais", ["filial_id"], ["id"])
    op.execute(sa.text("UPDATE usuarios SET filial_id = (SELECT id FROM filiais WHERE eh_matriz LIMIT 1) WHERE filial_id IS NULL"))

    op.add_column("pedidos", sa.Column("filial_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_pedidos_filial", "pedidos", "filiais", ["filial_id"], ["id"])
    op.execute(sa.text("UPDATE pedidos SET filial_id = (SELECT id FROM filiais WHERE eh_matriz LIMIT 1) WHERE filial_id IS NULL"))


def downgrade() -> None:
    op.drop_constraint("fk_pedidos_filial", "pedidos", type_="foreignkey")
    op.drop_column("pedidos", "filial_id")
    op.drop_constraint("fk_usuarios_filial", "usuarios", type_="foreignkey")
    op.drop_column("usuarios", "filial_id")
    op.drop_table("filiais")
