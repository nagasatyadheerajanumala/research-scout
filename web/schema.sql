CREATE TABLE IF NOT EXISTS scout_jobs (
  id TEXT PRIMARY KEY, token_hash TEXT NOT NULL, ip_hash TEXT NOT NULL, day TEXT NOT NULL,
  state TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'running', version INTEGER NOT NULL DEFAULT 0,
  lease TEXT, lease_until INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS scout_jobs_ip_day ON scout_jobs(ip_hash,day);
CREATE INDEX IF NOT EXISTS scout_jobs_expiry ON scout_jobs(expires_at);
CREATE TABLE IF NOT EXISTS scout_usage (
  id TEXT PRIMARY KEY, day TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount >= 0),
  settled INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS scout_usage_day ON scout_usage(day);
