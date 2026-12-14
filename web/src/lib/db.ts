import { DatabaseSync } from 'node:sqlite';
import { DB_FILE } from './env';
import type { SlackUser } from './session';
import { NO_TIMINGS, type Timings } from './timings';

export interface Watch {
  channelId: string;
  timings: Timings | null;
}

export interface Prefs {
  defaults: Timings;
  watches: Watch[];
}

export const DEFAULT_TIMINGS: Timings = NO_TIMINGS;

let db: DatabaseSync | undefined;

function open(): DatabaseSync {
  if (db) return db;
  db = new DatabaseSync(DB_FILE);
  db.exec(`
    PRAGMA journal_mode = WAL;
    PRAGMA busy_timeout = 5000;
    CREATE TABLE IF NOT EXISTS users (
      user_id        TEXT PRIMARY KEY,
      team_id        TEXT NOT NULL,
      name           TEXT NOT NULL,
      on_announce    INTEGER NOT NULL DEFAULT 0,
      on_live        INTEGER NOT NULL DEFAULT 0,
      remind_minutes TEXT NOT NULL DEFAULT '',     -- comma-separated, e.g. "120,60"
      updated_at     TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS watches (
      user_id        TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
      channel_id     TEXT NOT NULL,                 -- YouTube channel ID, as Holodex uses
      on_announce    INTEGER,                       -- these three: NULL = use the user's defaults
      on_live        INTEGER,
      remind_minutes TEXT,
      PRIMARY KEY (user_id, channel_id)
    );
  `);
  
  const cols = new Set((db.prepare('PRAGMA table_info(watches)').all() as { name: string }[]).map((c) => c.name));
  for (const [col, type] of [['on_announce', 'INTEGER'], ['on_live', 'INTEGER'], ['remind_minutes', 'TEXT']]) {
    if (!cols.has(col)) db.exec(`ALTER TABLE watches ADD COLUMN ${col} ${type}`);
  }
  return db;
}

type TimingRow = { on_announce: number | null; on_live: number | null; remind_minutes: string | null };

function rowToTimings(r: TimingRow): Timings {
  return {
    onAnnounce: r.on_announce === 1,
    onLive: r.on_live === 1,
    remindMinutes: (r.remind_minutes ?? '').split(',').filter(Boolean).map(Number),
  };
}

function timingValues(t: Timings): [number, number, string] {
  return [t.onAnnounce ? 1 : 0, t.onLive ? 1 : 0, t.remindMinutes.join(',')];
}

export function getPrefs(userId: string): Prefs {
  const d = open();
  const user = d.prepare('SELECT on_announce, on_live, remind_minutes FROM users WHERE user_id = ?').get(userId) as
    | TimingRow
    | undefined;
  const rows = d
    .prepare('SELECT channel_id, on_announce, on_live, remind_minutes FROM watches WHERE user_id = ?')
    .all(userId) as (TimingRow & { channel_id: string })[];
  return {
    defaults: user ? rowToTimings(user) : DEFAULT_TIMINGS,
    watches: rows.map((r) => ({ channelId: r.channel_id, timings: r.on_announce === null ? null : rowToTimings(r) })),
  };
}

function ensureUser(d: DatabaseSync, user: SlackUser): void {
  d.prepare(`
    INSERT INTO users (user_id, team_id, name, on_announce, on_live, remind_minutes, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(user_id) DO UPDATE SET team_id = excluded.team_id, name = excluded.name
  `).run(user.userId, user.teamId, user.name, ...timingValues(DEFAULT_TIMINGS), new Date().toISOString());
}

export function registerUser(user: SlackUser): boolean {
  const d = open();
  const existed = d.prepare('SELECT 1 FROM users WHERE user_id = ?').get(user.userId) !== undefined;
  ensureUser(d, user);
  return !existed;
}

export function deleteUser(userId: string): void {
  const d = open();
  d.prepare('DELETE FROM watches WHERE user_id = ?').run(userId);
  d.prepare('DELETE FROM users WHERE user_id = ?').run(userId);
}

export function saveTimings(user: SlackUser, t: Timings): void {
  const d = open();
  ensureUser(d, user);
  d.prepare('UPDATE users SET on_announce = ?, on_live = ?, remind_minutes = ?, updated_at = ? WHERE user_id = ?').run(
    ...timingValues(t), new Date().toISOString(), user.userId,
  );
}

export function saveWatchTimings(user: SlackUser, channelId: string, t: Timings | null): void {
  const values = t ? timingValues(t) : [null, null, null];
  open()
    .prepare('UPDATE watches SET on_announce = ?, on_live = ?, remind_minutes = ? WHERE user_id = ? AND channel_id = ?')
    .run(...values, user.userId, channelId);
}

export function addWatch(user: SlackUser, channelId: string): void {
  const d = open();
  ensureUser(d, user);
  d.prepare('INSERT OR IGNORE INTO watches (user_id, channel_id) VALUES (?, ?)').run(user.userId, channelId);
}

export function removeWatch(user: SlackUser, channelId: string): void {
  open().prepare('DELETE FROM watches WHERE user_id = ? AND channel_id = ?').run(user.userId, channelId);
}
