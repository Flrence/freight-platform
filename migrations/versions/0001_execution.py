"""Execution."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        CREATE TABLE carriers (
            id uuid PRIMARY KEY,
            name text NOT NULL CHECK (btrim(name) <> ''),
            moderation_status text NOT NULL
                CHECK (moderation_status IN ('pending', 'approved', 'rejected')),
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE accounts (
            id uuid PRIMARY KEY,
            email text NOT NULL UNIQUE CHECK (btrim(email) <> ''),
            password_hash text NOT NULL CHECK (password_hash LIKE '$argon2id$%'),
            role text NOT NULL CHECK (role IN ('customer', 'carrier', 'driver', 'admin')),
            status text NOT NULL CHECK (status IN ('pending', 'active', 'blocked')),
            carrier_id uuid REFERENCES carriers ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE drivers (
            id uuid PRIMARY KEY,
            account_id uuid NOT NULL UNIQUE REFERENCES accounts ON DELETE RESTRICT,
            carrier_id uuid NOT NULL REFERENCES carriers ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE vehicles (
            id uuid PRIMARY KEY,
            carrier_id uuid NOT NULL REFERENCES carriers ON DELETE RESTRICT,
            plate text NOT NULL UNIQUE CHECK (btrim(plate) <> ''),
            capacity_kg numeric NOT NULL CHECK (capacity_kg > 0),
            length_m numeric NOT NULL CHECK (length_m > 0),
            width_m numeric NOT NULL CHECK (width_m > 0),
            height_m numeric NOT NULL CHECK (height_m > 0),
            available boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE orders (
            id uuid PRIMARY KEY,
            customer_id uuid NOT NULL REFERENCES accounts ON DELETE RESTRICT,
            carrier_id uuid NOT NULL REFERENCES carriers ON DELETE RESTRICT,
            previous_order_id uuid REFERENCES orders ON DELETE RESTRICT,
            cargo_type text NOT NULL CHECK (btrim(cargo_type) <> ''),
            cargo_description text NOT NULL CHECK (btrim(cargo_description) <> ''),
            mass_kg numeric NOT NULL CHECK (mass_kg > 0),
            cargo_length_m numeric NOT NULL CHECK (cargo_length_m > 0),
            cargo_width_m numeric NOT NULL CHECK (cargo_width_m > 0),
            cargo_height_m numeric NOT NULL CHECK (cargo_height_m > 0),
            pickup_address text NOT NULL CHECK (btrim(pickup_address) <> ''),
            delivery_address text NOT NULL CHECK (btrim(delivery_address) <> ''),
            distance_km numeric NOT NULL CHECK (distance_km >= 0),
            rate_snapshot numeric NOT NULL CHECK (rate_snapshot >= 0),
            cargo_factor_snapshot numeric NOT NULL CHECK (cargo_factor_snapshot > 0),
            mass_factor_snapshot numeric NOT NULL CHECK (mass_factor_snapshot > 0),
            minimum_minor_snapshot bigint NOT NULL CHECK (minimum_minor_snapshot >= 0),
            price_minor bigint NOT NULL CHECK (price_minor >= minimum_minor_snapshot),
            currency text NOT NULL CHECK (currency = 'RUB'),
            status text NOT NULL CHECK (status IN ('pending', 'accepted', 'rejected', 'cancelled',
                                                   'expired', 'completed')),
            urgency text NOT NULL CHECK (urgency IN ('standard', 'urgent')),
            pickup_at timestamptz NOT NULL,
            planned_end timestamptz,
            response_deadline timestamptz NOT NULL,
            confirmed_at timestamptz,
            confirmation_mode text CHECK (confirmation_mode IN ('manual', 'automatic')),
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (planned_end IS NULL OR planned_end > pickup_at),
            CHECK (status <> 'accepted' OR planned_end IS NOT NULL)
        )
    """)
    op.execute("""
        CREATE TABLE trips (
            id uuid PRIMARY KEY,
            order_id uuid NOT NULL UNIQUE REFERENCES orders ON DELETE RESTRICT,
            status text NOT NULL CHECK (status IN ('assigned', 'loading', 'in_transit',
                                                   'delivered', 'cancelled', 'expired')),
            version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
            planned_start timestamptz NOT NULL,
            planned_end timestamptz NOT NULL,
            delivered_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (planned_start < planned_end)
        )
    """)
    op.execute("""
        CREATE TABLE assignments (
            id uuid PRIMARY KEY,
            trip_id uuid NOT NULL REFERENCES trips ON DELETE RESTRICT,
            driver_id uuid NOT NULL REFERENCES drivers ON DELETE RESTRICT,
            vehicle_id uuid NOT NULL REFERENCES vehicles ON DELETE RESTRICT,
            actor_id uuid REFERENCES accounts ON DELETE RESTRICT,
            reason text CHECK (btrim(reason) <> ''),
            planned_start timestamptz NOT NULL,
            planned_end timestamptz NOT NULL,
            released_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (planned_start < planned_end),
            CONSTRAINT assignments_driver_overlap EXCLUDE USING gist (
                driver_id WITH =, tstzrange(planned_start, planned_end, '[)') WITH &&
            ) WHERE (released_at IS NULL),
            CONSTRAINT assignments_vehicle_overlap EXCLUDE USING gist (
                vehicle_id WITH =, tstzrange(planned_start, planned_end, '[)') WITH &&
            ) WHERE (released_at IS NULL)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX assignments_one_active_per_trip ON assignments (trip_id)
        WHERE released_at IS NULL
    """)
    op.execute("""
        CREATE TABLE resource_states (
            id uuid PRIMARY KEY,
            driver_id uuid UNIQUE REFERENCES drivers ON DELETE RESTRICT,
            vehicle_id uuid UNIQUE REFERENCES vehicles ON DELETE RESTRICT,
            actual_trip_id uuid REFERENCES trips ON DELETE RESTRICT,
            reconciled boolean NOT NULL DEFAULT false,
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (num_nonnulls(driver_id, vehicle_id) = 1)
        )
    """)


def downgrade() -> None:
    # btree_gist may be shared by other applications in the same database.
    op.execute(
        "DROP TABLE resource_states, assignments, trips, orders, "
        "vehicles, drivers, accounts, carriers"
    )
