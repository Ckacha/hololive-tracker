import type { APIRoute } from 'astro';
import { addWatch, removeWatch, saveTimings, saveWatchTimings } from '../lib/db';
import { getMemberGroups } from '../lib/members';
import { getSession } from '../lib/session';
import { parseTimings } from '../lib/timings';

export const POST: APIRoute = async ({ request, cookies, redirect }) => {
  const user = getSession(cookies);
  if (!user) return redirect('/');

  const form = await request.formData();
  const action = String(form.get('action') ?? '');
  const member = String(form.get('member') ?? '');

  if (action === 'timings') {
    saveTimings(user, parseTimings(form));
    return redirect('/?saved=1');
  }

  if (action === 'member_timings' && member) {
    saveWatchTimings(user, member, form.has('reset') ? null : parseTimings(form));
    return redirect(`/?saved=${encodeURIComponent(member)}#m-${encodeURIComponent(member)}`);
  }

  if (action === 'add' && member) {
    // weird id halluciation happens sometimes hrmmm
    const known = (await getMemberGroups()).some((g) => g.members.some((m) => m.id === member));
    if (!known) return redirect('/');
    addWatch(user, member);
    return redirect(`/?added=${encodeURIComponent(member)}`);
  }

  if (action === 'remove' && member) {
    removeWatch(user, member);
    return redirect(`/?removed=${encodeURIComponent(member)}`);
  }

  return redirect('/');
};
