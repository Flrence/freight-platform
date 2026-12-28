-- Run on the M09 demonstration database after loading the seed.
-- All bulk rows and index changes are rolled back.
\set ON_ERROR_STOP on
BEGIN;

INSERT INTO orders (
    id, customer_id, carrier_id, cargo_type, cargo_description, mass_kg,
    cargo_length_m, cargo_width_m, cargo_height_m, pickup_address, delivery_address,
    distance_km, rate_snapshot, cargo_factor_snapshot, mass_factor_snapshot,
    minimum_minor_snapshot, price_minor, currency, status, urgency, pickup_at,
    planned_end, response_deadline
)
SELECT gen_random_uuid(), customer_id, carrier_id, cargo_type, cargo_description, mass_kg,
       cargo_length_m, cargo_width_m, cargo_height_m, pickup_address, delivery_address,
       distance_km, rate_snapshot, cargo_factor_snapshot, mass_factor_snapshot,
       minimum_minor_snapshot, price_minor, currency, status, urgency,
       timestamp with time zone '2040-01-01 00:00+00' + n * interval '1 hour',
       timestamp with time zone '2040-01-01 00:30+00' + n * interval '1 hour',
       timestamp with time zone '2039-12-31 23:00+00' + n * interval '1 hour'
FROM orders
CROSS JOIN generate_series(1, 12000) AS series(n)
WHERE id = '60000000-0000-4000-8000-000000000001';

INSERT INTO trips (id, order_id, status, planned_start, planned_end)
SELECT id, id, 'assigned', pickup_at, planned_end FROM orders
WHERE pickup_at >= timestamptz '2040-01-01 00:00+00'
  AND pickup_at < timestamptz '2042-01-01 00:00+00';

INSERT INTO assignments (id, trip_id, driver_id, vehicle_id, planned_start, planned_end)
SELECT gen_random_uuid(), id,
       CASE WHEN planned_start < timestamptz '2040-01-02 00:00+00'
            THEN '30000000-0000-4000-8000-000000000001'::uuid
            ELSE '30000000-0000-4000-8000-000000000002'::uuid END,
       CASE WHEN planned_start < timestamptz '2040-01-02 00:00+00'
            THEN '40000000-0000-4000-8000-000000000001'::uuid
            ELSE '40000000-0000-4000-8000-000000000002'::uuid END,
       planned_start, planned_end
FROM trips WHERE planned_start >= timestamptz '2040-01-01 00:00+00'
  AND planned_start < timestamptz '2042-01-01 00:00+00';

ANALYZE assignments;
ANALYZE trips;
ANALYZE orders;

PREPARE schedule(uuid, uuid) AS
    SELECT t.id AS trip_id, t.order_id, a.driver_id, a.vehicle_id,
           a.planned_start, a.planned_end, o.carrier_id, o.pickup_address, o.delivery_address
    FROM assignments a
    JOIN trips t ON t.id = a.trip_id
    JOIN orders o ON o.id = t.order_id
    WHERE a.released_at IS NULL AND (a.driver_id = $1 OR a.vehicle_id = $2)
      AND NOT EXISTS (
          SELECT 1 FROM assignment_transitions r WHERE r.assignment_id = a.id
      );

SELECT id AS history_trip_id FROM trips WHERE planned_start = '2040-01-01 01:00+00' \gset

PREPARE history(uuid) AS
    SELECT a.id, a.driver_id, a.vehicle_id, r.released_at
    FROM assignments a
    LEFT JOIN assignment_transitions r ON r.assignment_id = a.id
    WHERE a.trip_id = $1
    ORDER BY a.created_at, a.id;

\echo With indexes
EXPLAIN (ANALYZE, BUFFERS) EXECUTE schedule(
    '30000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001'
);
EXPLAIN (ANALYZE, BUFFERS) EXECUTE history(:'history_trip_id');

DROP INDEX assignments_trip_history;

\echo Without additional indexes
EXPLAIN (ANALYZE, BUFFERS) EXECUTE schedule(
    '30000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001'
);
EXPLAIN (ANALYZE, BUFFERS) EXECUTE history(:'history_trip_id');

ROLLBACK;
