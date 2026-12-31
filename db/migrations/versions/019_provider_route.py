"""Which provider path a Gateway call took: vertex, ai_studio or a provider name."""
from alembic import op

revision = '019_provider_route'
down_revision = '018_monitoring_series_key'
branch_labels = depends_on = None


def upgrade():
    op.execute('ALTER TABLE fact_call ADD COLUMN provider_route TEXT')
    # Successful gateway rows carry the upstream name, not an alias, so its prefix is safe.
    # A Vertex express call also starts with `gemini/` and is labelled ai_studio here: only the
    # Gateway ledger knows its endpoint. `db/load_gateway.py --routes-only` afterwards corrects those rows.
    op.execute("UPDATE fact_call SET provider_route = CASE split_part(raw_model, '/', 1) "
               "WHEN 'vertex_ai' THEN 'vertex' ELSE 'ai_studio' END "
               "WHERE source = 'gateway' AND outcome = 'success' "
               "AND split_part(raw_model, '/', 1) IN ('vertex_ai', 'gemini')")


def downgrade():
    op.execute('ALTER TABLE fact_call DROP COLUMN provider_route')
