import type { APIRoute } from 'astro';
import { confirmation, type Change } from '../lib/confirmations';
import { addWatch, getPrefs, removeWatch, saveTimings, saveWatchTimings } from '../lib/db';
import { getMemberGroups } from '../lib/members';
import { getSession, type SlackUser } from '../lib/session';
import { sendDm } from '../lib/slack';
import { parseTimings } from '../lib/timings';

async function dmConfirmation(user: SlackUser, change: Change): Promise<void> {
  const groups = await getMemberGroups().catch(() => []);
  const names = new Map(groups.flatMap((g) => g.members.map((m) => [m.id, m.name] as const)));
  await sendDm(user.userId, confirmation(change, getPrefs(user.userId), (id) => names.get(id) ?? id));
}

export const POST: APIRoute = async ({ request, cookies, redirect }) => {
  const user = getSession(cookies);
  if (!user) return redirect('/');

  const form = await request.formData();
  const action = String(form.get('action') ?? '');
  const member = String(form.get('member') ?? '');
  const confirm = (change: Change) =>
    dmConfirmation(user, change).catch((e) => console.error('Confirmation DM failed:', e));

  if (action === 'timings') {
    saveTimings(user, parseTimings(form));
    confirm({ action: 'timings' });
    return redirect('/?saved=1');
  }

  if (action === 'member_timings' && member) {
    saveWatchTimings(user, member, form.has('reset') ? null : parseTimings(form));
    confirm({ action: 'member_timings', member });
    return redirect(`/?saved=${encodeURIComponent(member)}#m-${encodeURIComponent(member)}`);
  }

  if (action === 'add' && member) {
    // weird id halluciation happens sometimes hrmmm
    const known = (await getMemberGroups()).some((g) => g.members.some((m) => m.id === member));
    if (!known) return redirect('/');
    addWatch(user, member);
    confirm({ action: 'add', member });
    return redirect(`/?added=${encodeURIComponent(member)}`);
  }

  if (action === 'remove' && member) {
    removeWatch(user, member);
    confirm({ action: 'remove', member });
    return redirect(`/?removed=${encodeURIComponent(member)}`);
  }

  return redirect('/');
};
