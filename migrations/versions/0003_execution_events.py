"""Execution events."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE trip_events (
            id uuid PRIMARY KEY,
            trip_id uuid NOT NULL REFERENCES trips ON DELETE RESTRICT,
            actor_id uuid REFERENCES accounts ON DELETE RESTRICT,
            stage text NOT NULL CHECK (stage IN ('assigned', 'loading', 'in_transit',
                                                 'delivered', 'problem', 'cancelled', 'expired')),
            problem_description text CHECK (btrim(problem_description) <> ''),
            occurred_at timestamptz NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (stage <> 'problem' OR problem_description IS NOT NULL)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE trip_events")
