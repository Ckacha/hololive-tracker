import type { APIRoute } from 'astro';
import { addWatch, removeWatch, saveTimings, TIMINGS } from '../lib/db';
import { getMemberGroups } from '../lib/members';
import { getSession } from '../lib/session';

const REMIND_OPTIONS = new Set<string>(TIMINGS.map((t) => t.key).filter((k) => /^\d+$/.test(k)));

export const POST: APIRoute = async ({ request, cookies, redirect }) => {
  const user = getSession(cookies);
  if (!user) return redirect('/');

  const form = await request.formData();
  const action = String(form.get('action') ?? '');
  const member = String(form.get('member') ?? '');

  if (action === 'timings') {
    const picked = new Set(form.getAll('timing').map(String));
    saveTimings(user, {
      onAnnounce: picked.has('announce'),
      onLive: picked.has('live'),
      remindMinutes: [...picked].filter((t) => REMIND_OPTIONS.has(t)).map(Number).sort((a, b) => b - a),
    });
    return redirect('/?saved=1');
  }

  if (action === 'add' && member) {
    // weird id halluciation happens sometimes hrmmm
    const known = (await getMemberGroups()).some((g) => g.members.some((m) => m.id === member));
    if (known) addWatch(user, member);
    return redirect('/');
  }

  if (action === 'remove' && member) {
    removeWatch(user, member);
    return redirect('/');
  }

  return redirect('/');
};
