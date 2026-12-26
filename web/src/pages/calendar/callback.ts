import type { APIRoute } from 'astro';
import { connectGoogle, googleReady } from '../../lib/google';
import { getSession } from '../../lib/session';

export const GET: APIRoute = async ({ url, cookies, redirect }) => {
  const code = url.searchParams.get('code');
  const state = url.searchParams.get('state');
  const expected = cookies.get('google_state')?.value;
  cookies.delete('google_state', { path: '/' });

  const user = getSession(cookies);
  if (!user || !googleReady) return redirect('/');
  if (!state || state !== expected) return redirect('/?error=state');
  if (!code) return redirect('/?error=google-denied');

  try {
    return redirect((await connectGoogle(user, code)) ? '/?done=calendar' : '/?error=google-denied');
  } catch (e) {
    console.error('Google Calendar connect failed:', e);
    return redirect('/?error=google');
  }
};
