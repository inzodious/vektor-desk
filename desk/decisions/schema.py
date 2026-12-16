import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS risk_profiles (
  version INTEGER PRIMARY KEY,
  hash TEXT NOT NULL,
  answers TEXT NOT NULL,
  result TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile_versions (
  version INTEGER PRIMARY KEY,
  hash TEXT NOT NULL,
  source TEXT NOT NULL,
  body TEXT NOT NULL,
  warnings TEXT NOT NULL DEFAULT '[]',
  rules_version INTEGER NOT NULL,
  loaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rules_versions (
  version INTEGER PRIMARY KEY,
  hash TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL,
  decision_id TEXT
);
CREATE TABLE IF NOT EXISTS profile_passes (
  id TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS profile_state (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  checked_at TEXT NOT NULL,
  source TEXT NOT NULL,
  error TEXT
);
CREATE TABLE IF NOT EXISTS decisions (
  id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  origin TEXT NOT NULL,
  run_id TEXT,
  kind TEXT NOT NULL,
  title TEXT,
  symbol TEXT,
  account TEXT,
  amount_usd REAL,
  shares REAL,
  funding TEXT,
  thesis TEXT,
  bear_case TEXT,
  invalidation TEXT,
  horizon TEXT,
  rule_served TEXT,
  confidence REAL,
  numbers_used TEXT NOT NULL DEFAULT '[]',
  sources TEXT NOT NULL DEFAULT '[]',
  order_ticket TEXT,
  skeptic TEXT,
  expires_at TEXT,
  status TEXT NOT NULL,
  status_reason TEXT,
  snoozed_until TEXT,
  override INTEGER NOT NULL DEFAULT 0,
  override_reason TEXT,
  preflight_status TEXT NOT NULL DEFAULT 'none',
  preflight TEXT,
  preflight_at TEXT,
  tax_impact TEXT,
  profile_version INTEGER,
  rules_version INTEGER,
  decided_at TEXT,
  placed_at TEXT,
  filled_at TEXT,
  fill TEXT,
  activity_id TEXT UNIQUE,
  subject TEXT,
  as_of TEXT,
  valid TEXT,
  replaced_by TEXT,
  CHECK (status IN ('proposed', 'snoozed', 'approved', 'placed', 'filled', 'done', 'dismissed', 'passed', 'expired', 'rejected', 'logged')),
  CHECK (preflight_status IN ('none', 'pending', 'clear', 'flagged', 'blocked', 'error'))
);
CREATE INDEX IF NOT EXISTS decisions_status ON decisions (status, created_at);
CREATE INDEX IF NOT EXISTS decisions_origin ON decisions (origin, created_at);
CREATE INDEX IF NOT EXISTS decisions_symbol ON decisions (symbol, created_at);
CREATE TABLE IF NOT EXISTS decision_events (
  seq INTEGER PRIMARY KEY,
  decision_id TEXT NOT NULL REFERENCES decisions (id),
  at TEXT NOT NULL,
  event TEXT NOT NULL,
  reason TEXT,
  detail TEXT
);
CREATE INDEX IF NOT EXISTS decision_events_decision ON decision_events (decision_id, seq);
CREATE TABLE IF NOT EXISTS plan_events (
  id TEXT PRIMARY KEY,
  date TEXT NOT NULL,
  title TEXT NOT NULL,
  note TEXT,
  kind TEXT NOT NULL DEFAULT 'note',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS plan_events_date ON plan_events (date);
CREATE TABLE IF NOT EXISTS stock_plans (
  symbol TEXT NOT NULL,
  version INTEGER NOT NULL,
  status TEXT NOT NULL,
  author TEXT NOT NULL,
  run_id TEXT,
  model TEXT,
  summary TEXT,
  hash TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL,
  approved_at TEXT,
  PRIMARY KEY (symbol, version)
);
CREATE TABLE IF NOT EXISTS loose_steps (
  id TEXT PRIMARY KEY,
  decision_id TEXT UNIQUE,
  symbol TEXT,
  kind TEXT NOT NULL,
  said TEXT NOT NULL,
  phrase TEXT,
  due TEXT,
  until TEXT,
  status TEXT NOT NULL CHECK (status IN ('open', 'standing', 'skipped', 'removed', 'done', 'retired')),
  status_reason TEXT,
  said_on TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS flight_plans (
  version INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  written TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  body TEXT NOT NULL,
  loaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS strategy_boards (
  version INTEGER PRIMARY KEY AUTOINCREMENT,
  written TEXT NOT NULL,
  prices_through TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  body TEXT NOT NULL,
  loaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkpoint_marks (
  key TEXT PRIMARY KEY,
  state TEXT NOT NULL CHECK (state IN ('passed', 'missed')),
  judged_by TEXT NOT NULL CHECK (judged_by IN ('desk', 'you')),
  value TEXT,
  reason TEXT,
  for_date TEXT,
  judged_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS given_steps (
  id TEXT PRIMARY KEY,
  key TEXT NOT NULL UNIQUE,
  plan TEXT NOT NULL,
  plan_date TEXT NOT NULL,
  text TEXT NOT NULL,
  why TEXT,
  symbol TEXT,
  due TEXT NOT NULL,
  until TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('open', 'done', 'passed', 'replaced')),
  status_reason TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plan_step_state (
  symbol TEXT NOT NULL,
  step_id TEXT NOT NULL,
  done_on TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (symbol, step_id)
);
"""

ADDED = {"decisions": {"subject": "TEXT", "as_of": "TEXT", "valid": "TEXT", "replaced_by": "TEXT"}, "given_steps": {"seq": "INTEGER"}}
INDEXES = "CREATE INDEX IF NOT EXISTS decisions_subject ON decisions (origin, subject, status);"


def apply(conn: sqlite3.Connection) -> None:
    for table, columns in ADDED.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name in have:
                continue
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            except sqlite3.OperationalError as e:
                if "duplicate column" not in str(e).lower():
                    raise
    conn.execute(INDEXES)
