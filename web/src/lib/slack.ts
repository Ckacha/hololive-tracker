import { createHmac, timingSafeEqual } from 'node:crypto';
import { SITE_URL, SLACK_BOT_TOKEN, SLACK_CLIENT_ID, SLACK_CLIENT_SECRET, SLACK_SIGNING_SECRET } from './env';
import type { SlackUser } from './session';

export const REDIRECT_URI = `${SITE_URL}/auth/callback`;
export function authorizeUrl(state: string, nonce: string): string {
  const params = new URLSearchParams({
    response_type: 'code',
    scope: 'openid profile',
    client_id: SLACK_CLIENT_ID,
    redirect_uri: REDIRECT_URI,
    state,
    nonce,
  });
  return `https://slack.com/openid/connect/authorize?${params}`;
}

async function slackApi(method: string, init: RequestInit): Promise<any> {
  const res = await fetch(`https://slack.com/api/${method}`, { method: 'POST', ...init });
  const data = await res.json();
  if (!data.ok) throw new Error(`${method}: ${data.error ?? res.status}`);
  return data;
}

export async function userFromCode(code: string): Promise<{ user: SlackUser; teamDomain?: string }> {
  const token = await slackApi('openid.connect.token', {
    body: new URLSearchParams({
      grant_type: 'authorization_code',
      client_id: SLACK_CLIENT_ID,
      client_secret: SLACK_CLIENT_SECRET,
      code,
      redirect_uri: REDIRECT_URI,
    }),
  });
  const info = await slackApi('openid.connect.userInfo', {
    headers: { Authorization: `Bearer ${token.access_token}` },
  });
  return {
    user: {
      userId: info['https://slack.com/user_id'],
      teamId: info['https://slack.com/team_id'],
      name: info.name ?? info.given_name ?? 'there',
      picture: info['https://slack.com/user_image_192'] ?? info.picture,
    },
    teamDomain: info['https://slack.com/team_domain'],
  };
}

let botTeamId: string | null | undefined;

export async function botTeam(): Promise<string | null> {
  if (botTeamId !== undefined) return botTeamId;
  if (!SLACK_BOT_TOKEN) return (botTeamId = null);
  const auth = await slackApi('auth.test', { headers: { Authorization: `Bearer ${SLACK_BOT_TOKEN}` } });
  return (botTeamId = auth.team_id ?? null);
}

export async function sendDm(userId: string, text: string): Promise<void> {
  await slackApi('chat.postMessage', {
    headers: { Authorization: `Bearer ${SLACK_BOT_TOKEN}`, 'Content-Type': 'application/json; charset=utf-8' },
    body: JSON.stringify({ channel: userId, text, unfurl_links: false }),
  });
}

export function welcomeText(name: string, teamDomain?: string): string {
  const manage = teamDomain ? `https://${teamDomain}.slack.com/apps/manage` : 'https://slack.com/apps/manage';
  return [
    `Hey ${name}, I'm connected now! :wave:`,
    `Pick members and notification times at ${SITE_URL} and I'll DM you here when they stream.`,
    '',
    `*To disconnect:* open <${manage}|Manage apps> in Slack, find this app, and remove your authorization. ` +
      'I\'ll delete your settings and stop messaging you.',
  ].join('\n');
}

export function isFromSlack(body: string, timestamp: string | null, signature: string | null): boolean {
  if (!SLACK_SIGNING_SECRET || !timestamp || !signature) return false;
  if (Math.abs(Date.now() / 1000 - Number(timestamp)) > 60 * 5) return false;
  const expected = Buffer.from(
    'v0=' + createHmac('sha256', SLACK_SIGNING_SECRET).update(`v0:${timestamp}:${body}`).digest('hex'),
  );
  const given = Buffer.from(signature);
  return expected.length === given.length && timingSafeEqual(expected, given);
}
