import { createECDH } from 'node:crypto';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';

export const REPO_ROOT = resolve(process.cwd(), '..');
const envFile = process.env.ENV_FILE ?? resolve(REPO_ROOT, '.env');
if (existsSync(envFile)) process.loadEnvFile(envFile);

export const BOT_ENV = (process.env.BOT_ENV ?? 'prod').toLowerCase();

function envSetting(name: string): string {
  const value = process.env[`${BOT_ENV.toUpperCase()}_${name}`];
  if (value) return value;
  return BOT_ENV === 'prod' ? (process.env[name] ?? '') : '';
}

export const SLACK_CLIENT_ID = envSetting('SLACK_CLIENT_ID');
export const SLACK_CLIENT_SECRET = envSetting('SLACK_CLIENT_SECRET');
export const SLACK_BOT_TOKEN = envSetting('SLACK_BOT_TOKEN');
export const SLACK_SIGNING_SECRET = envSetting('SLACK_SIGNING_SECRET');
export const OWNER_SLACK_ID = envSetting('OWNER_SLACK_ID');
export const SITE_URL = envSetting('SITE_URL').replace(/\/$/, '');
export const GOOGLE_CLIENT_ID = envSetting('GOOGLE_CLIENT_ID');
export const GOOGLE_CLIENT_SECRET = envSetting('GOOGLE_CLIENT_SECRET');
export const RESEND_API_KEY = envSetting('RESEND_API_KEY');
export const EMAIL_FROM = envSetting('EMAIL_FROM');
export const emailReady = Boolean(RESEND_API_KEY && EMAIL_FROM);
const vapidPrivateKey = envSetting('VAPID_PRIVATE_KEY');

function vapidPublicKey(): string {
  if (!vapidPrivateKey) return '';
  const ecdh = createECDH('prime256v1');
  ecdh.setPrivateKey(Buffer.from(vapidPrivateKey, 'base64url'));
  return ecdh.getPublicKey('base64url');
}

export const VAPID_PUBLIC_KEY = vapidPublicKey();
export const SESSION_SECRET = process.env.SESSION_SECRET ?? '';
export const HOLODEX_API_KEY = process.env.HOLODEX_API_KEY ?? '';
export const ORG = process.env.ORG ?? 'Hololive';
export const DB_FILE = resolve(REPO_ROOT, process.env.DB_FILE ?? 'tracker.db');

export function missingAuthSettings(): string[] {
  const missing: string[] = [];
  const p = BOT_ENV === 'prod' ? '' : `${BOT_ENV.toUpperCase()}_`;
  if (!SLACK_CLIENT_ID) missing.push(`${p}SLACK_CLIENT_ID`);
  if (!SLACK_CLIENT_SECRET) missing.push(`${p}SLACK_CLIENT_SECRET`);
  if (!SITE_URL) missing.push(`${p}SITE_URL`);
  if (SESSION_SECRET.length < 32) missing.push('SESSION_SECRET (32+ random characters)');
  return missing;
}
