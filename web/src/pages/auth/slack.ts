import type { APIRoute } from 'astro';
import { randomBytes } from 'node:crypto';
import { missingAuthSettings } from '../../lib/env';
import { cookieOptions } from '../../lib/session';
import { authorizeUrl } from '../../lib/slack';

export const GET: APIRoute = ({ url, cookies, redirect }) => {
  if (missingAuthSettings().length) return redirect('/?error=setup');
  const withEmail = url.searchParams.has('email');
  const state = (withEmail ? 'email.' : '') + randomBytes(16).toString('base64url');
  const nonce = randomBytes(16).toString('base64url');
  cookies.set('oauth_state', state, cookieOptions(600));
  return redirect(authorizeUrl(state, nonce, withEmail));
};
