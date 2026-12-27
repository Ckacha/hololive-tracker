-- ok what if i used aritable for this
BEGIN IMMEDIATE;

ALTER TABLE calendar_events ADD COLUMN ended INTEGER NOT NULL DEFAULT 0;

PRAGMA user_version = 4;
COMMIT;
