import { deleteCalendarAccount, getCalendarAccount, saveCalendarAccount } from './db';
import { GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, SITE_URL } from './env';
import type { SlackUser } from './session';

const SCOPE = 'https://www.googleapis.com/auth/calendar.app.created';
const REDIRECT_URI = `${SITE_URL}/calendar/callback`;
const CALENDARS = 'https://www.googleapis.com/calendar/v3/calendars';

export const googleReady = Boolean(GOOGLE_CLIENT_ID && GOOGLE_CLIENT_SECRET && SITE_URL);
export const isConnected = (userId: string) => Boolean(getCalendarAccount(userId)?.refreshToken);

export function googleUrl(state: string): string {
  const params = new URLSearchParams({
    response_type: 'code',
    client_id: GOOGLE_CLIENT_ID,
    redirect_uri: REDIRECT_URI,
    scope: SCOPE,
    state,
    access_type: 'offline',
    prompt: 'consent',
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${params}`;
}

async function getTokens(params: Record<string, string>): Promise<any> {
  const res = await fetch('https://oauth2.googleapis.com/token', {
    method: 'POST',
    body: new URLSearchParams({ client_id: GOOGLE_CLIENT_ID, client_secret: GOOGLE_CLIENT_SECRET, ...params }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(`Google token: ${data.error ?? res.status}`);
  return data;
}

function calendarApi(accessToken: string, path = '', init: RequestInit = {}): Promise<Response> {
  return fetch(`${CALENDARS}${path}`, {
    ...init,
    headers: { Authorization: `Bearer ${accessToken}`, 'Content-Type': 'application/json' },
  });
}

async function createCalendar(accessToken: string): Promise<string> {
  const res = await calendarApi(accessToken, '', {
    method: 'POST',
    body: JSON.stringify({ summary: 'Hololive', description: `Streams from your cards at ${SITE_URL}` }),
  });
  if (!res.ok) throw new Error(`Google calendar: ${res.status} ${await res.text()}`);
  return (await res.json()).id;
}

export async function connectGoogle(user: SlackUser, code: string): Promise<boolean> {
  const tokens = await getTokens({ grant_type: 'authorization_code', code, redirect_uri: REDIRECT_URI });
  if (!String(tokens.scope ?? '').split(' ').includes(SCOPE)) return false;
  if (!tokens.refresh_token) throw new Error('Google sent no refresh token');

  let calendarId = getCalendarAccount(user.userId)?.calendarId;
  if (calendarId && !(await calendarApi(tokens.access_token, `/${encodeURIComponent(calendarId)}`)).ok) calendarId = undefined;
  calendarId ??= await createCalendar(tokens.access_token);

  saveCalendarAccount(user, tokens.refresh_token, calendarId);
  return true;
}

export async function disconnectGoogle(userId: string): Promise<void> {
  const account = getCalendarAccount(userId);
  if (!account) return;
  deleteCalendarAccount(userId);
  if (!account.refreshToken) return;
  const { access_token } = await getTokens({ grant_type: 'refresh_token', refresh_token: account.refreshToken });
  const res = await calendarApi(access_token, `/${encodeURIComponent(account.calendarId)}`, { method: 'DELETE' });
  if (!res.ok) console.error('Deleting the Google calendar failed:', res.status);
  await fetch('https://oauth2.googleapis.com/revoke', {
    method: 'POST',
    body: new URLSearchParams({ token: account.refreshToken }),
  });
}