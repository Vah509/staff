"""Користувачі, фірми, відповідальні особи."""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def _text(name):
    return sa.Column(name, sa.String(), nullable=False, server_default="")


def upgrade() -> None:
    has = sa.inspect(op.get_bind()).has_table
    if not has("app_user"):
        op.create_table("app_user", sa.Column("id", sa.Integer(), primary_key=True),
                        sa.Column("email", sa.String(), nullable=False, unique=True), _text("nick"))
    if not has("firm"):
        op.create_table("firm", sa.Column("id", sa.Integer(), primary_key=True),
                        sa.Column("name", sa.String(), nullable=False), _text("code"), _text("details"))
    if not has("official"):
        op.create_table("official", sa.Column("id", sa.Integer(), primary_key=True),
                        sa.Column("firm_id", sa.Integer(), sa.ForeignKey("firm.id"), nullable=False, index=True),
                        sa.Column("role", sa.String(), nullable=False),
                        sa.Column("full_name", sa.String(), nullable=False), _text("position"),
                        sa.Column("since", sa.Date(), nullable=False))


def downgrade() -> None:
    for table in ("official", "firm", "app_user"):
        op.drop_table(table)
