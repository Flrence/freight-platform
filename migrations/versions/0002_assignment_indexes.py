"""Assignment indexes."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Full per-trip history ordered by created_at and id, including released rows.
    # The exclusion indexes from 0001 already serve the active resource lookup.
    op.execute("CREATE INDEX assignments_trip_history ON assignments (trip_id, created_at, id)")


def downgrade() -> None:
    op.execute("DROP INDEX assignments_trip_history")
