"""Use the release journal as the sole source of release details."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _lock() -> None:
    op.execute("LOCK TABLE assignments IN ACCESS EXCLUSIVE MODE")
    op.execute("LOCK TABLE assignment_transitions IN ACCESS EXCLUSIVE MODE")


def _drop_active_guards() -> None:
    op.execute("DROP INDEX assignments_one_active_per_trip")
    op.execute("""
        ALTER TABLE assignments
            DROP CONSTRAINT assignments_driver_overlap,
            DROP CONSTRAINT assignments_vehicle_overlap
    """)


def upgrade() -> None:
    _lock()
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM assignments a
                LEFT JOIN assignment_transitions r ON r.assignment_id = a.id
                WHERE (a.released_at IS NULL AND (
                    r.assignment_id IS NOT NULL OR a.actor_id IS NOT NULL OR a.reason IS NOT NULL
                )) OR (
                    a.released_at IS NOT NULL AND (a.released_at, a.actor_id, a.reason)
                    IS DISTINCT FROM (r.released_at, r.actor_id, r.reason)
                )
            ) THEN
                RAISE EXCEPTION 'Assignment releases must be reconciled before contraction';
            END IF;
        END;
        $$
    """)
    op.execute("ALTER TABLE assignments ADD COLUMN is_active boolean NOT NULL DEFAULT true")
    op.execute("""
        UPDATE assignments a SET is_active = false
        FROM assignment_transitions r WHERE r.assignment_id = a.id
    """)
    _drop_active_guards()
    op.execute("""
        ALTER TABLE assignments
            ADD CONSTRAINT assignments_driver_overlap EXCLUDE USING gist (
                driver_id WITH =, tstzrange(planned_start, planned_end, '[)') WITH &&
            ) WHERE (is_active),
            ADD CONSTRAINT assignments_vehicle_overlap EXCLUDE USING gist (
                vehicle_id WITH =, tstzrange(planned_start, planned_end, '[)') WITH &&
            ) WHERE (is_active)
    """)
    op.execute("""
        CREATE UNIQUE INDEX assignments_one_active_per_trip ON assignments (trip_id)
        WHERE is_active
    """)
    op.execute("DROP TRIGGER assignments_mirror_release ON assignments")
    op.execute("""
        ALTER TABLE assignments DROP COLUMN released_at, DROP COLUMN actor_id, DROP COLUMN reason
    """)
    op.execute("""
        CREATE FUNCTION check_assignment_activity() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.is_active = EXISTS (
                SELECT 1 FROM assignment_transitions WHERE assignment_id = NEW.id
            ) THEN
                RAISE EXCEPTION 'Assignment activity must match the release journal'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER assignments_check_activity
        BEFORE INSERT OR UPDATE OF is_active, id ON assignments
        FOR EACH ROW EXECUTE FUNCTION check_assignment_activity()
    """)
    op.execute("""
        CREATE FUNCTION apply_assignment_release() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                UPDATE assignments SET is_active = false WHERE id = NEW.assignment_id;
                RETURN NEW;
            END IF;
            IF TG_OP = 'DELETE' OR NEW.assignment_id IS DISTINCT FROM OLD.assignment_id THEN
                RAISE EXCEPTION 'An assignment release cannot be removed or moved'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER assignment_transitions_apply_release
        AFTER INSERT OR UPDATE OF assignment_id OR DELETE ON assignment_transitions
        FOR EACH ROW EXECUTE FUNCTION apply_assignment_release()
    """)


def downgrade() -> None:
    """Rebuild the legacy fields from the journal; no active metadata was discarded."""
    _lock()
    op.execute("DROP TRIGGER assignment_transitions_apply_release ON assignment_transitions")
    op.execute("DROP FUNCTION apply_assignment_release()")
    op.execute("DROP TRIGGER assignments_check_activity ON assignments")
    op.execute("DROP FUNCTION check_assignment_activity()")
    op.execute("""
        ALTER TABLE assignments
            ADD COLUMN released_at timestamptz,
            ADD COLUMN actor_id uuid REFERENCES accounts ON DELETE RESTRICT,
            ADD COLUMN reason text CHECK (btrim(reason) <> '')
    """)
    op.execute("""
        UPDATE assignments a SET released_at = r.released_at, actor_id = r.actor_id,
            reason = r.reason
        FROM assignment_transitions r WHERE r.assignment_id = a.id
    """)
    _drop_active_guards()
    op.execute("""
        ALTER TABLE assignments
            ADD CONSTRAINT assignments_driver_overlap EXCLUDE USING gist (
                driver_id WITH =, tstzrange(planned_start, planned_end, '[)') WITH &&
            ) WHERE (released_at IS NULL),
            ADD CONSTRAINT assignments_vehicle_overlap EXCLUDE USING gist (
                vehicle_id WITH =, tstzrange(planned_start, planned_end, '[)') WITH &&
            ) WHERE (released_at IS NULL)
    """)
    op.execute("""
        CREATE UNIQUE INDEX assignments_one_active_per_trip ON assignments (trip_id)
        WHERE released_at IS NULL
    """)
    op.execute("ALTER TABLE assignments DROP COLUMN is_active")
    op.execute("""
        CREATE TRIGGER assignments_mirror_release
        AFTER INSERT OR UPDATE OF released_at, actor_id, reason ON assignments
        FOR EACH ROW EXECUTE FUNCTION mirror_assignment_release()
    """)
