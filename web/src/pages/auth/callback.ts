import type { APIRoute } from 'astro';
import { setSession } from '../../lib/session';
import { botTeam, userFromCode } from '../../lib/slack';

export const GET: APIRoute = async ({ url, cookies, redirect }) => {
  const code = url.searchParams.get('code');
  const state = url.searchParams.get('state');
  const expected = cookies.get('oauth_state')?.value;
  cookies.delete('oauth_state', { path: '/' });

  if (url.searchParams.get('error')) return redirect('/?error=denied');
  if (!code || !state || state !== expected) return redirect('/?error=state');

  try {
    const user = await userFromCode(code);
    const team = await botTeam();
    if (team && user.teamId !== team) return redirect('/?error=workspace');
    setSession(cookies, user);
    return redirect('/');
  } catch (e) {
    console.error('Slack sign-in failed:', e);
    return redirect('/?error=slack');
  }
};
