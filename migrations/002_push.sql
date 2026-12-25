BEGIN IMMEDIATE;
ALTER TABLE cards ADD COLUMN send_to TEXT NOT NULL DEFAULT 'slack';

CREATE TABLE push_devices (
  endpoint   TEXT PRIMARY KEY,   
  user_id    TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  p256dh     TEXT NOT NULL,      
  auth       TEXT NOT NULL,    
  created_at TEXT NOT NULL
);
CREATE INDEX push_devices_user ON push_devices(user_id);

PRAGMA user_version = 2;
COMMIT;
