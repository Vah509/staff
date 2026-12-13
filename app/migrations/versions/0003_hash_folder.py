"""file_hash, person folder"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('document', sa.Column('file_hash', sa.String(), nullable=False, server_default=''))
    op.add_column('person', sa.Column('folder', sa.String(), nullable=False, server_default=''))


def downgrade() -> None:
    op.drop_column('person', 'folder')
    op.drop_column('document', 'file_hash')
