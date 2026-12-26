import type { APIRoute } from 'astro';
import { disconnectGoogle } from '../../lib/google';
import { getSession } from '../../lib/session';

export const POST: APIRoute = async ({ cookies, redirect }) => {
  const user = getSession(cookies);
  if (!user) return redirect('/');
  try {
    await disconnectGoogle(user.userId);
  } catch (e) {
    console.error('Google Calendar cleanup failed:', e);
    return redirect('/?error=google-cleanup');
  }
  return redirect('/?done=calendar-off');
};
