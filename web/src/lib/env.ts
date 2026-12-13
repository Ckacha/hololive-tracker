import { existsSync } from 'node:fs';
import { resolve } from 'node:path';

const envFile = process.env.ENV_FILE ?? resolve(process.cwd(), '..', '.env');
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
export const SITE_URL = envSetting('SITE_URL').replace(/\/$/, '');
export const SESSION_SECRET = process.env.SESSION_SECRET ?? '';

export function missingAuthSettings(): string[] {
  const missing: string[] = [];
  const p = BOT_ENV.toUpperCase();
  if (!SLACK_CLIENT_ID) missing.push(`${p}_SLACK_CLIENT_ID`);
  if (!SLACK_CLIENT_SECRET) missing.push(`${p}_SLACK_CLIENT_SECRET`);
  if (!SITE_URL) missing.push(`${p}_SITE_URL`);
  if (SESSION_SECRET.length < 32) missing.push('SESSION_SECRET (32+ random characters)');
  return missing;
}
