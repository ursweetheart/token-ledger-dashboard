"""Co Gateway thi lay Gateway; hoa don va monitoring chi bu cho cho Gateway khong co

Revision ID: 017_gateway_takeover
Revises: 016_agent_health
Create Date: 2026-12-24

Chot voi nguoi dung 24/12/2026. Ly le va so do nam o dau
db/migrations/sql/017_gateway_takeover.sql.
"""
from pathlib import Path
from alembic import op

revision = '017_gateway_takeover'
down_revision = '016_agent_health'
branch_labels = None
depends_on = None


def upgrade():
    sql = Path(__file__).resolve().parents[1] / 'sql' / '017_gateway_takeover.sql'
    with op.get_bind().connection.cursor() as cur:
        cur.execute(sql.read_text(encoding='utf-8'))


def downgrade():
    raise NotImplementedError('Forward-only. DELETE FROM ref_gateway_takeover switches the rule off.')
