ALTER TABLE live_checks ADD COLUMN IF NOT EXISTS verified_micros bigint CHECK(verified_micros>=0);
ALTER TABLE live_checks ADD COLUMN IF NOT EXISTS verified_at timestamptz;
CREATE INDEX IF NOT EXISTS live_checks_month ON live_checks(project,created);
