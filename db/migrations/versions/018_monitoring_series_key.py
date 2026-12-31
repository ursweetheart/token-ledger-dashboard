"""Identity of one Monitoring measurement, so a load can merge instead of replace."""
from alembic import op

revision = '018_monitoring_series_key'
down_revision = '017_gateway_takeover'
branch_labels = depends_on = None


def upgrade():
    # NULL = loaded before this migration; the next full load replaces those rows.
    op.execute('ALTER TABLE fact_monitoring ADD COLUMN series_key TEXT')
    op.execute('CREATE UNIQUE INDEX fact_monitoring_series_key ON fact_monitoring (series_key)')


def downgrade():
    op.execute('ALTER TABLE fact_monitoring DROP COLUMN series_key')
