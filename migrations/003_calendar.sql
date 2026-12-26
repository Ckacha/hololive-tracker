BEGIN IMMEDIATE;

CREATE TABLE calendar_accounts (
  user_id       TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
  refresh_token TEXT NOT NULL,
  calendar_id   TEXT NOT NULL,
  connected_at  TEXT NOT NULL
);

CREATE TABLE calendar_events (
  user_id   TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  video_id  TEXT NOT NULL,
  starts_at TEXT NOT NULL,
  event     TEXT NOT NULL,
  PRIMARY KEY (user_id, video_id)
);

PRAGMA user_version = 3;
COMMIT;