-- One stable lookup salt for the legacy shared "demo" username.
CREATE TABLE IF NOT EXISTS viewer_settings (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    salt uuid NOT NULL DEFAULT gen_random_uuid()
);
INSERT INTO viewer_settings(singleton) VALUES (true) ON CONFLICT DO NOTHING;
