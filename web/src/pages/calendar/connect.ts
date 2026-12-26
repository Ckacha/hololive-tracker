import type { APIRoute } from 'astro';
import { randomBytes } from 'node:crypto';
import { googleReady, googleUrl, isConnected } from '../../lib/google';
import { cookieOptions, getSession } from '../../lib/session';

export const GET: APIRoute = ({ cookies, redirect }) => {
  const user = getSession(cookies);
  if (!user || !googleReady || isConnected(user.userId)) return redirect('/');
  const state = randomBytes(16).toString('base64url');
  cookies.set('google_state', state, cookieOptions(600));
  return redirect(googleUrl(state));
};
