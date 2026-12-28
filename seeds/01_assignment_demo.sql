-- Synthetic data for M09 only. These accounts have no usable login credentials.
BEGIN;

INSERT INTO carriers (id, name, moderation_status) VALUES
    ('10000000-0000-4000-8000-000000000001', 'Перевозчик 1', 'approved'),
    ('10000000-0000-4000-8000-000000000002', 'Перевозчик 2', 'approved')
ON CONFLICT (id) DO NOTHING;

INSERT INTO accounts (id, email, password_hash, role, status, carrier_id) VALUES
    ('20000000-0000-4000-8000-000000000001', 'customer@example.invalid', '$argon2id$disabled', 'customer', 'active', NULL),
    ('20000000-0000-4000-8000-000000000002', 'driver1@example.invalid', '$argon2id$disabled',
     'driver', 'active', '10000000-0000-4000-8000-000000000001'),
    ('20000000-0000-4000-8000-000000000003', 'driver2@example.invalid', '$argon2id$disabled',
     'driver', 'active', '10000000-0000-4000-8000-000000000001'),
    ('20000000-0000-4000-8000-000000000004', 'driver3@example.invalid', '$argon2id$disabled',
     'driver', 'active', '10000000-0000-4000-8000-000000000002')
ON CONFLICT (id) DO NOTHING;

INSERT INTO drivers (id, account_id, carrier_id) VALUES
    ('30000000-0000-4000-8000-000000000001', '20000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001'),
    ('30000000-0000-4000-8000-000000000002', '20000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001'),
    ('30000000-0000-4000-8000-000000000003', '20000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000002')
ON CONFLICT (id) DO NOTHING;

INSERT INTO vehicles (id, carrier_id, plate, capacity_kg, length_m, width_m, height_m) VALUES
    ('40000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', 'DEMO-1', 2000, 4, 2, 2),
    ('40000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', 'DEMO-2', 2000, 4, 2, 2),
    ('40000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000002', 'DEMO-3', 2000, 4, 2, 2)
ON CONFLICT (id) DO NOTHING;

INSERT INTO resource_states (id, driver_id, vehicle_id, reconciled) VALUES
    ('50000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000001', NULL, true),
    ('50000000-0000-4000-8000-000000000002', '30000000-0000-4000-8000-000000000002', NULL, true),
    ('50000000-0000-4000-8000-000000000003', '30000000-0000-4000-8000-000000000003', NULL, true),
    ('50000000-0000-4000-8000-000000000004', NULL, '40000000-0000-4000-8000-000000000001', true),
    ('50000000-0000-4000-8000-000000000005', NULL, '40000000-0000-4000-8000-000000000002', true),
    ('50000000-0000-4000-8000-000000000006', NULL, '40000000-0000-4000-8000-000000000003', true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO orders (
    id, customer_id, carrier_id, cargo_type, cargo_description, mass_kg,
    cargo_length_m, cargo_width_m, cargo_height_m, pickup_address, delivery_address,
    distance_km, rate_snapshot, cargo_factor_snapshot, mass_factor_snapshot,
    minimum_minor_snapshot, price_minor, currency, status, urgency, pickup_at,
    planned_end, response_deadline
)
SELECT demo.id, '20000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', 'general', 'Учебный груз', 500,
       1, 1, 1, 'Омск, склад А', 'Омск, склад А',
       10, 40, 1, 1, 150000, 150000, 'RUB', 'accepted', 'standard', demo.starts,
       demo.starts + interval '3 hours 30 minutes', demo.starts - interval '1 hour'
FROM (VALUES
    ('60000000-0000-4000-8000-000000000001'::uuid, now() + interval '1 day'),
    ('60000000-0000-4000-8000-000000000002'::uuid, now() + interval '1 day'),
    ('60000000-0000-4000-8000-000000000003'::uuid, now() + interval '1 day 3 hours 30 minutes'),
    ('60000000-0000-4000-8000-000000000004'::uuid, now() + interval '1 day 7 hours')
) AS demo(id, starts)
ON CONFLICT (id) DO NOTHING;

COMMIT;
