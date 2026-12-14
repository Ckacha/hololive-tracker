import { DatabaseSync } from 'node:sqlite';
import { DB_FILE } from './env';
import type { SlackUser } from './session';

export const TIMINGS = [
  { key: 'announce', label: 'When it\'s posted on YouTube' },
  { key: '120', label: '2 hours before' },
  { key: '60', label: '1 hour before' },
  { key: '30', label: '30 minutes before' },
  { key: 'live', label: 'When it goes live' },
] as const;

export interface Timings {
  onAnnounce: boolean;
  onLive: boolean;
  remindMinutes: number[];
}

export interface Prefs extends Timings {
  channelIds: string[];
}

export const DEFAULT_TIMINGS: Timings = { onAnnounce: false, onLive: false, remindMinutes: [] };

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
      user_id    TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
      channel_id TEXT NOT NULL,                     -- YouTube channel ID, as Holodex uses
      PRIMARY KEY (user_id, channel_id)
    );
  `);
  return db;
}

export function getPrefs(userId: string): Prefs {
  const d = open();
  const row = d.prepare('SELECT on_announce, on_live, remind_minutes FROM users WHERE user_id = ?').get(userId) as
    | { on_announce: number; on_live: number; remind_minutes: string }
    | undefined;
  const watches = d.prepare('SELECT channel_id FROM watches WHERE user_id = ?').all(userId) as { channel_id: string }[];
  const timings: Timings = row
    ? {
        onAnnounce: row.on_announce === 1,
        onLive: row.on_live === 1,
        remindMinutes: row.remind_minutes.split(',').filter(Boolean).map(Number),
      }
    : DEFAULT_TIMINGS;
  return { ...timings, channelIds: watches.map((w) => w.channel_id) };
}

function ensureUser(d: DatabaseSync, user: SlackUser): void {
  d.prepare(`
    INSERT INTO users (user_id, team_id, name, on_announce, on_live, remind_minutes, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(user_id) DO UPDATE SET team_id = excluded.team_id, name = excluded.name
  `).run(
    user.userId, user.teamId, user.name,
    DEFAULT_TIMINGS.onAnnounce ? 1 : 0, DEFAULT_TIMINGS.onLive ? 1 : 0,
    DEFAULT_TIMINGS.remindMinutes.join(','), new Date().toISOString(),
  );
}

export function saveTimings(user: SlackUser, t: Timings): void {
  const d = open();
  ensureUser(d, user);
  d.prepare('UPDATE users SET on_announce = ?, on_live = ?, remind_minutes = ?, updated_at = ? WHERE user_id = ?').run(
    t.onAnnounce ? 1 : 0, t.onLive ? 1 : 0, t.remindMinutes.join(','), new Date().toISOString(), user.userId,
  );
}

export function addWatch(user: SlackUser, channelId: string): void {
  const d = open();
  ensureUser(d, user);
  d.prepare('INSERT OR IGNORE INTO watches (user_id, channel_id) VALUES (?, ?)').run(user.userId, channelId);
}

export function removeWatch(user: SlackUser, channelId: string): void {
  open().prepare('DELETE FROM watches WHERE user_id = ? AND channel_id = ?').run(user.userId, channelId);
}
