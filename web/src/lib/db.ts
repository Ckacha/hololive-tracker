import { randomUUID } from 'node:crypto';
import { readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import type { Card, CardInput } from './cards';
import { DB_FILE, REPO_ROOT } from './env';
import type { SlackUser } from './session';

export const MAX_CARDS = 50;

const MAX_PUSH_DEVICES = 10;
const MAX_EMAILS_PER_DAY = 25; // same as MAX_PER_DAY in bot/mail.py
const MIGRATIONS = resolve(REPO_ROOT, 'migrations');

let db: DatabaseSync | undefined;

function migrate(d: DatabaseSync): void {
  const version = () => (d.prepare('PRAGMA user_version').get() as { user_version: number }).user_version;
  for (const file of readdirSync(MIGRATIONS).filter((f) => f.endsWith('.sql')).sort()) {
    const number = parseInt(file, 10);
    if (version() >= number) continue;
    try {
      d.exec(readFileSync(resolve(MIGRATIONS, file), 'utf-8'));
    } catch (e) {
      if (d.isTransaction) d.exec('ROLLBACK');
      if (version() < number) throw e;
    }
  }
}

function open(): DatabaseSync {
  if (db) return db;
  const d = new DatabaseSync(DB_FILE);
  try {
    d.exec('PRAGMA busy_timeout = 5000; PRAGMA journal_mode = WAL;');
    migrate(d);
  } catch (e) {
    d.close();
    throw e;
  }
  return (db = d);
}

interface CardRow {
  id: number;
  name: string;
  everyone: number;
  members: string;
  sources: string;
  types: string;
  topics: string;
  include_words: string;
  exclude_words: string;
  on_announce: number;
  on_live: number;
  remind_minutes: string;
  send_to: string;
  paused: number;
}

const split = (text: string) => text.split(',').filter(Boolean);

function rowToCard(r: CardRow): Card {
  return {
    id: r.id,
    name: r.name,
    everyone: r.everyone === 1,
    members: split(r.members),
    sources: split(r.sources),
    types: split(r.types),
    topics: split(r.topics),
    includeWords: split(r.include_words),
    excludeWords: split(r.exclude_words),
    timings: {
      onAnnounce: r.on_announce === 1,
      onLive: r.on_live === 1,
      remindMinutes: split(r.remind_minutes).map(Number),
    },
    sendTo: split(r.send_to),
    paused: r.paused === 1,
  };
}

function cardValues(c: CardInput): (string | number)[] {
  return [
    c.name,
    c.everyone ? 1 : 0,
    c.members.join(','),
    c.sources.join(','),
    c.types.join(','),
    c.topics.join(','),
    c.includeWords.join(','),
    c.excludeWords.join(','),
    c.timings.onAnnounce ? 1 : 0,
    c.timings.onLive ? 1 : 0,
    c.timings.remindMinutes.join(','),
    c.sendTo.join(','),
    new Date().toISOString(),
  ];
}

export function getCards(userId: string): Card[] {
  const rows = open().prepare('SELECT * FROM cards WHERE user_id = ? ORDER BY id').all(userId);
  return (rows as unknown as CardRow[]).map(rowToCard);
}

export function getCard(userId: string, id: number): Card | undefined {
  const row = open().prepare('SELECT * FROM cards WHERE user_id = ? AND id = ?').get(userId, id);
  return row && rowToCard(row as unknown as CardRow);
}

export function addCard(user: SlackUser, card: CardInput): void {
  const d = open();
  ensureUser(d, user);
  d.prepare(`
    INSERT INTO cards (name, everyone, members, sources, types, topics, include_words, exclude_words,
                       on_announce, on_live, remind_minutes, send_to, updated_at, user_id)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `).run(...cardValues(card), user.userId);
}

export function updateCard(userId: string, id: number, card: CardInput): void {
  open().prepare(`
    UPDATE cards SET name = ?, everyone = ?, members = ?, sources = ?, types = ?, topics = ?, include_words = ?,
                     exclude_words = ?, on_announce = ?, on_live = ?, remind_minutes = ?, send_to = ?, updated_at = ?
    WHERE user_id = ? AND id = ?
  `).run(...cardValues(card), userId, id);
}

export function setPaused(userId: string, id: number, paused: boolean): void {
  open()
    .prepare('UPDATE cards SET paused = ?, updated_at = ? WHERE user_id = ? AND id = ?')
    .run(paused ? 1 : 0, new Date().toISOString(), userId, id);
}

export function deleteCard(userId: string, id: number): void {
  open().prepare('DELETE FROM cards WHERE user_id = ? AND id = ?').run(userId, id);
}

function ensureUser(d: DatabaseSync, user: SlackUser): void {
  d.prepare(`
    INSERT INTO users (user_id, team_id, name, updated_at) VALUES (?, ?, ?, ?)
    ON CONFLICT(user_id) DO UPDATE SET team_id = excluded.team_id, name = excluded.name
  `).run(user.userId, user.teamId, user.name, new Date().toISOString());
}

export function registerUser(user: SlackUser): boolean {
  const d = open();
  const existed = d.prepare('SELECT 1 FROM users WHERE user_id = ?').get(user.userId) !== undefined;
  ensureUser(d, user);
  return !existed;
}

export interface PushDevice {
  endpoint: string;
  p256dh: string;
  auth: string;
}

export function savePushDevice(user: SlackUser, device: PushDevice): void {
  const d = open();
  ensureUser(d, user);
  d.prepare(`
    INSERT INTO push_devices (endpoint, user_id, p256dh, auth, created_at) VALUES (?, ?, ?, ?, ?)
    ON CONFLICT(endpoint) DO UPDATE SET user_id = excluded.user_id, p256dh = excluded.p256dh, auth = excluded.auth
  `).run(device.endpoint, user.userId, device.p256dh, device.auth, new Date().toISOString());
  d.prepare(`
    DELETE FROM push_devices WHERE user_id = ? AND endpoint NOT IN
      (SELECT endpoint FROM push_devices WHERE user_id = ? ORDER BY created_at DESC LIMIT ?)
  `).run(user.userId, user.userId, MAX_PUSH_DEVICES);
}

export function hasPushDevice(userId: string, endpoint: string): boolean {
  return open().prepare('SELECT 1 FROM push_devices WHERE user_id = ? AND endpoint = ?').get(userId, endpoint) !== undefined;
}

export function deletePushDevice(userId: string, endpoint: string): void {
  open().prepare('DELETE FROM push_devices WHERE user_id = ? AND endpoint = ?').run(userId, endpoint);
}

export interface CalendarAccount {
  refreshToken: string;
  calendarId: string;
}

export function getCalendarAccount(userId: string): CalendarAccount | undefined {
  const row = open()
    .prepare('SELECT refresh_token AS refreshToken, calendar_id AS calendarId FROM calendar_accounts WHERE user_id = ?')
    .get(userId);
  return row as unknown as CalendarAccount | undefined;
}

export function saveCalendarAccount(user: SlackUser, refreshToken: string, calendarId: string): void {
  const d = open();
  ensureUser(d, user);
  if (getCalendarAccount(user.userId)?.calendarId !== calendarId) {
    d.prepare('DELETE FROM calendar_events WHERE user_id = ?').run(user.userId);
  }
  d.prepare(`
    INSERT INTO calendar_accounts (user_id, refresh_token, calendar_id, connected_at) VALUES (?, ?, ?, ?)
    ON CONFLICT(user_id) DO UPDATE SET refresh_token = excluded.refresh_token, calendar_id = excluded.calendar_id,
                                       connected_at = excluded.connected_at
  `).run(user.userId, refreshToken, calendarId, new Date().toISOString());
}

export function deleteCalendarAccount(userId: string): void {
  const d = open();
  for (const table of ['calendar_accounts', 'calendar_events']) d.prepare(`DELETE FROM ${table} WHERE user_id = ?`).run(userId);
}

export function hasEmail(userId: string): boolean {
  return open().prepare('SELECT 1 FROM email_accounts WHERE user_id = ?').get(userId) !== undefined;
}

export function saveEmail(user: SlackUser, address: string): void {
  const d = open();
  ensureUser(d, user);
  d.prepare(`
    INSERT INTO email_accounts (user_id, address, connected_at) VALUES (?, ?, ?)
    ON CONFLICT(user_id) DO UPDATE SET address = excluded.address, connected_at = excluded.connected_at
  `).run(user.userId, address, new Date().toISOString());
}

export function deleteEmail(userId: string): void {
  open().prepare('DELETE FROM email_accounts WHERE user_id = ?').run(userId);
}

export function claimEmail(userId: string): string | undefined {
  const d = open();
  const row = d.prepare('SELECT address FROM email_accounts WHERE user_id = ?').get(userId) as { address: string } | undefined;
  if (!row) return undefined;
  const now = new Date().toISOString();
  const { sent } = d.prepare(`
    SELECT COUNT(*) AS sent FROM (SELECT DISTINCT video_id, sent_at FROM sent_dms
    WHERE user_id = ? AND kind LIKE 'email:%' AND sent_at >= ?)
  `).get(userId, now.slice(0, 10)) as { sent: number };
  if (sent >= MAX_EMAILS_PER_DAY) return undefined;
  d.prepare('INSERT INTO sent_dms (user_id, video_id, kind, sent_at) VALUES (?, ?, ?, ?)')
    .run(userId, `card:${randomUUID()}`, 'email:card', now);
  return row.address;
}

export interface Stats {
  users: number;
  activeUsers: number;
  activeCards: number;
}

export function getStats(): Stats {
  const row = open().prepare(`
    SELECT (SELECT COUNT(*) FROM users) AS users,
           COUNT(DISTINCT user_id) AS activeUsers,
           COUNT(*) AS activeCards
    FROM cards WHERE paused = 0
  `).get();
  return row as unknown as Stats;
}

export function deleteUser(userId: string): void {
  const d = open();
  deleteCalendarAccount(userId);
  for (const table of ['cards', 'watches', 'push_devices', 'email_accounts', 'users']) d.prepare(`DELETE FROM ${table} WHERE user_id = ?`).run(userId);
}