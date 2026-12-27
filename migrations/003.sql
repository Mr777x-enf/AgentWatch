ALTER TABLE policies ADD COLUMN IF NOT EXISTS thresholds integer[] NOT NULL DEFAULT '{50,75,90,100}';
ALTER TABLE usage_month ADD COLUMN IF NOT EXISTS reserved_refusals bigint NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS group_coverage (
    project uuid, period date, fingerprint text,
    admitted bigint NOT NULL DEFAULT 0, refused bigint NOT NULL DEFAULT 0,
    PRIMARY KEY (project, period, fingerprint),
    FOREIGN KEY (project, period) REFERENCES usage_month ON DELETE CASCADE
);
