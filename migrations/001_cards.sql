BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS users (
  user_id        TEXT PRIMARY KEY,
  team_id        TEXT NOT NULL,
  name           TEXT NOT NULL,
  on_announce    INTEGER NOT NULL DEFAULT 0,
  on_live        INTEGER NOT NULL DEFAULT 0,
  remind_minutes TEXT NOT NULL DEFAULT '',
  updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS watches (
  user_id        TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  channel_id     TEXT NOT NULL,
  on_announce    INTEGER,
  on_live        INTEGER,
  remind_minutes TEXT,
  PRIMARY KEY (user_id, channel_id)
);

CREATE TABLE IF NOT EXISTS cards (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id        TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  name           TEXT NOT NULL DEFAULT '',
  everyone       INTEGER NOT NULL DEFAULT 0,
  members        TEXT NOT NULL DEFAULT '',                    -- YouTube channel IDs
  sources        TEXT NOT NULL DEFAULT 'self',
  types          TEXT NOT NULL DEFAULT 'livestream,premiere',
  topics         TEXT NOT NULL DEFAULT '',                    -- empty = any topic
  include_words  TEXT NOT NULL DEFAULT '',
  exclude_words  TEXT NOT NULL DEFAULT '',
  on_announce    INTEGER NOT NULL DEFAULT 0,
  on_live        INTEGER NOT NULL DEFAULT 0,
  remind_minutes TEXT NOT NULL DEFAULT '',                    -- e.g. "120,60"
  paused         INTEGER NOT NULL DEFAULT 0,
  updated_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS cards_user ON cards(user_id);

INSERT INTO cards (user_id, members, on_announce, on_live, remind_minutes, updated_at)
SELECT w.user_id, group_concat(w.channel_id), u.on_announce, u.on_live, u.remind_minutes,
       strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
FROM watches w JOIN users u ON u.user_id = w.user_id
WHERE w.on_announce IS NULL AND (SELECT user_version FROM pragma_user_version) = 0
GROUP BY w.user_id;

INSERT INTO cards (user_id, members, on_announce, on_live, remind_minutes, updated_at)
SELECT w.user_id, w.channel_id, w.on_announce, COALESCE(w.on_live, 0), COALESCE(w.remind_minutes, ''),
       strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
FROM watches w JOIN users u ON u.user_id = w.user_id
WHERE w.on_announce IS NOT NULL AND (SELECT user_version FROM pragma_user_version) = 0;

PRAGMA user_version = 1;
COMMIT;
