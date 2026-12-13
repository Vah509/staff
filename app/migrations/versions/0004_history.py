"""history: change journal, person snapshot, confirmed_by"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'change',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('person_id', sa.Integer(), sa.ForeignKey('person.id'), nullable=False),
        *[sa.Column(n, sa.String(), nullable=False) for n in ('field', 'old', 'new', 'author', 'source', 'note')],
        sa.Column('date_effective', sa.Date(), nullable=False),
        sa.Column('applied', sa.Boolean(), nullable=False),
        sa.Column('document_id', sa.Integer(), sa.ForeignKey('document.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_change_person_id', 'change', ['person_id'])
    op.add_column('person', sa.Column('current', sa.JSON(), nullable=False, server_default='{}'))
    op.add_column('person', sa.Column('dates', sa.JSON(), nullable=False, server_default='{}'))
    op.add_column('document', sa.Column('confirmed_by', sa.String(), nullable=False, server_default=''))
    op.add_column('document', sa.Column('confirmed_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_table('change')
    op.drop_column('person', 'current')
    op.drop_column('person', 'dates')
    op.drop_column('document', 'confirmed_by')
    op.drop_column('document', 'confirmed_at')
