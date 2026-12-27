BEGIN IMMEDIATE;

CREATE TABLE email_accounts (
  user_id      TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
  address      TEXT NOT NULL,
  connected_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sent_dms (
  user_id  TEXT NOT NULL,
  video_id TEXT NOT NULL,
  kind     TEXT NOT NULL,
  sent_at  TEXT NOT NULL,
  PRIMARY KEY (user_id, video_id, kind)
);

PRAGMA user_version = 5;
COMMIT;
