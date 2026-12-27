import type { APIRoute } from 'astro';
import { deleteEmail } from '../../lib/db';
import { getSession } from '../../lib/session';

export const POST: APIRoute = ({ cookies, redirect }) => {
  const user = getSession(cookies);
  if (!user) return redirect('/');
  deleteEmail(user.userId);
  return redirect('/?done=email-off');
};
