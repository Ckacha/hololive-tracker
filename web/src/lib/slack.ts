import { execFile } from 'node:child_process';
import { createHmac, timingSafeEqual } from 'node:crypto';
import { promisify } from 'node:util';
import { OWNER_SLACK_ID, REPO_ROOT, SITE_URL, SLACK_BOT_TOKEN, SLACK_CLIENT_ID, SLACK_CLIENT_SECRET, SLACK_SIGNING_SECRET } from './env';
import type { Stats } from './db';
import type { SlackUser } from './session';

export const REDIRECT_URI = `${SITE_URL}/auth/callback`;
export function authorizeUrl(state: string, nonce: string, withEmail = false): string {
  const params = new URLSearchParams({
    response_type: 'code',
    scope: withEmail ? 'openid profile email' : 'openid profile',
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

export async function userFromCode(code: string): Promise<{ user: SlackUser; teamDomain?: string; email?: string }> {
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
    email: info.email_verified ? info.email : undefined,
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

export function manageAppsUrl(teamDomain?: string): string {
  return teamDomain ? `https://${teamDomain}.slack.com/apps/manage` : 'https://slack.com/apps/manage';
}

function optionLines(teamDomain?: string): string[] {
  return [
    `• To delete a set notification, go to <${SITE_URL}|the site> and pause or delete its card.`,
    `• Disconnect: open <${manageAppsUrl(teamDomain)}|Manage apps> in Slack, find this app, and remove your ` +
      'authorization. I\'ll delete your settings and stop messaging you.',
  ];
}

export function signInText(name: string, firstTime: boolean, teamDomain?: string): string {
  return [
    firstTime ? `Hey ${name}, I'm connected now! :hii:` : `Hey ${name}, you just signed in to the tracker. :hii:`,
    `Make notification cards at ${SITE_URL} and I'll DM you here when something matches.`,
    '',
    ...optionLines(teamDomain),
  ].join('\n');
}

export function helpText(): string {
  return [
    `Here are some options:`,
    `• Make or edit notification cards: go to <${SITE_URL}|the site> and sign in with Slack.`,
    ...optionLines(),
  ].join('\n');
}

export const NOT_HELP_TEXT = 'Need some help? Ask `help` and I\'ll show you some options.';

export function isHelpRequest(text: string): boolean {
  return /\bhelp\b/i.test(text);
}

export function isStatsRequest(text: string): boolean {
  return /\bstats\b/i.test(text);
}

export function isTransferRequest(text: string, userId: string): boolean {
  return Boolean(OWNER_SLACK_ID) && userId === OWNER_SLACK_ID && /^\s*transfer\b/i.test(text);
}

const run = promisify(execFile);

export async function requestTransfer(): Promise<string> {
  const python = process.platform === 'win32' ? 'python' : 'python3';
  try {
    const { stdout } = await run(python, ['-m', 'recorder.transfer', 'request'], { cwd: REPO_ROOT, timeout: 15_000 });
    return stdout.trim();
  } catch (e) {
    console.error('Transfer request failed:', e);
    return ':x: Couldn\'t start the transfer. The site\'s log says why.';
  }
}

export function statsText({ users, activeUsers, activeCards }: Stats): string {
  return [
    '*Bot stats*',
    `• Signed-up users: ${users}`,
    `• Users with an active card: ${activeUsers}`,
    `• Active cards: ${activeCards}`,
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
