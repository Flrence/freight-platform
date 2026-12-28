"""Assignment transitions."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE assignment_transitions (
            assignment_id uuid PRIMARY KEY REFERENCES assignments ON DELETE RESTRICT,
            released_at timestamptz NOT NULL,
            actor_id uuid REFERENCES accounts ON DELETE RESTRICT,
            reason text CHECK (btrim(reason) <> '')
        )
    """)
    op.execute("""
        INSERT INTO assignment_transitions (assignment_id, released_at, actor_id, reason)
        SELECT id, released_at, actor_id, reason FROM assignments WHERE released_at IS NOT NULL
    """)
    op.execute("""
        CREATE FUNCTION mirror_assignment_release() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.released_at IS NULL THEN
                DELETE FROM assignment_transitions WHERE assignment_id = NEW.id;
            ELSE
                INSERT INTO assignment_transitions (assignment_id, released_at, actor_id, reason)
                VALUES (NEW.id, NEW.released_at, NEW.actor_id, NEW.reason)
                ON CONFLICT (assignment_id) DO UPDATE SET
                    released_at = EXCLUDED.released_at,
                    actor_id = EXCLUDED.actor_id,
                    reason = EXCLUDED.reason;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER assignments_mirror_release
        AFTER INSERT OR UPDATE OF released_at, actor_id, reason ON assignments
        FOR EACH ROW EXECUTE FUNCTION mirror_assignment_release()
    """)


def downgrade() -> None:
    # The original columns are still authoritative in this release.
    op.execute("DROP TRIGGER assignments_mirror_release ON assignments")
    op.execute("DROP FUNCTION mirror_assignment_release()")
    op.execute("DROP TABLE assignment_transitions")
