import { SITE_URL, SLACK_BOT_TOKEN, SLACK_CLIENT_ID, SLACK_CLIENT_SECRET } from './env';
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

export async function userFromCode(code: string): Promise<SlackUser> {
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
    userId: info['https://slack.com/user_id'],
    teamId: info['https://slack.com/team_id'],
    name: info.name ?? info.given_name ?? 'there',
    picture: info['https://slack.com/user_image_192'] ?? info.picture,
  };
}

let botTeamId: string | null | undefined;

export async function botTeam(): Promise<string | null> {
  if (botTeamId !== undefined) return botTeamId;
  if (!SLACK_BOT_TOKEN) return (botTeamId = null);
  const auth = await slackApi('auth.test', { headers: { Authorization: `Bearer ${SLACK_BOT_TOKEN}` } });
  return (botTeamId = auth.team_id ?? null);
}
