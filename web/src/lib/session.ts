import { createHmac, timingSafeEqual } from 'node:crypto';
import type { AstroCookies } from 'astro';
import { SESSION_SECRET, SITE_URL } from './env';

export interface SlackUser {
  userId: string;
  teamId: string;
  name: string;
  picture?: string;
}

const COOKIE = 'session';
const MAX_AGE = 60 * 60 * 24 * 30; 

function sign(data: string): string {
  return createHmac('sha256', SESSION_SECRET).update(data).digest('base64url');
}

export function cookieOptions(maxAge: number) {
  return {
    path: '/',
    httpOnly: true,
    sameSite: 'lax' as const,
    secure: SITE_URL.startsWith('https://'),
    maxAge,
  };
}

export function setSession(cookies: AstroCookies, user: SlackUser): void {
  const body = Buffer.from(JSON.stringify({ ...user, exp: Date.now() + MAX_AGE * 1000 })).toString('base64url');
  cookies.set(COOKIE, `${body}.${sign(body)}`, cookieOptions(MAX_AGE));
}

export function getSession(cookies: AstroCookies): SlackUser | null {
  const raw = cookies.get(COOKIE)?.value;
  if (!raw || !SESSION_SECRET) return null;
  const [body, mac] = raw.split('.');
  if (!body || !mac) return null;
  const expected = Buffer.from(sign(body));
  const given = Buffer.from(mac);
  if (expected.length !== given.length || !timingSafeEqual(expected, given)) return null;
  try {
    const data = JSON.parse(Buffer.from(body, 'base64url').toString());
    if (typeof data.exp !== 'number' || data.exp < Date.now()) return null;
    const { userId, teamId, name, picture } = data;
    return { userId, teamId, name, picture };
  } catch {
    return null;
  }
}

export function clearSession(cookies: AstroCookies): void {
  cookies.delete(COOKIE, { path: '/' });
}
