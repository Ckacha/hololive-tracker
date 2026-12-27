import type { APIRoute } from 'astro';
import { cardTitle } from '../../lib/cards';
import { emailConnected } from '../../lib/confirmations';
import { getCards, registerUser, saveEmail } from '../../lib/db';
import { memberNames } from '../../lib/members';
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
    const { user, teamDomain, email } = await userFromCode(code);
    const team = await botTeam();
    if (team && user.teamId !== team) return redirect('/?error=workspace');
    setSession(cookies, user);

    if (state.startsWith('email.')) {
      if (!email) return redirect('/?error=email');
      saveEmail(user, email);
      const names = await memberNames();
      const titles = getCards(user.userId).filter((c) => !c.paused && c.sendTo.includes('email')).map((c) => cardTitle(c, (m) => names.get(m) ?? m));
      emailConnected(user.userId, titles).catch((e) => console.error('Confirmation email failed:', e));
      return redirect('/?done=email');
    }

    const firstTime = registerUser(user);
    sendDm(user.userId, signInText(user.name, firstTime, teamDomain)).catch((e) => console.error('Sign-in DM failed:', e));
    return redirect('/');
  } catch (e) {
    console.error('Slack sign-in failed:', e);
    return redirect('/?error=slack');
  }
};
