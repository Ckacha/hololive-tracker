import type { APIRoute } from 'astro';
import { registerUser } from '../../lib/db';
import { setSession } from '../../lib/session';
import { botTeam, sendDm, signInText, userFromCode } from '../../lib/slack';

export const GET: APIRoute = async ({ url, cookies, redirect }) => {
  const code = url.searchParams.get('code');
  const state = url.searchParams.get('state');
  const expected = cookies.get('oauth_state')?.value;
  cookies.delete('oauth_state', { path: '/' });

  if (url.searchParams.get('error')) return redirect('/?error=denied');
  if (!code || !state || state !== expected) return redirect('/?error=state');

  try {
    const { user, teamDomain } = await userFromCode(code);
    const team = await botTeam();
    if (team && user.teamId !== team) return redirect('/?error=workspace');
    setSession(cookies, user);

    const firstTime = registerUser(user);
    sendDm(user.userId, signInText(user.name, firstTime, teamDomain)).catch((e) => console.error('Sign-in DM failed:', e));
    return redirect('/');
  } catch (e) {
    console.error('Slack sign-in failed:', e);
    return redirect('/?error=slack');
  }
};
