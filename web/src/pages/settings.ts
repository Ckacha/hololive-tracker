import type { APIRoute } from 'astro';
import { cardTitle } from '../lib/cards';
import { confirmation, type CardChange } from '../lib/confirmations';
import { deleteCard, getCard, setPaused } from '../lib/db';
import { memberNames } from '../lib/members';
import { getSession } from '../lib/session';
import { sendDm } from '../lib/slack';

export const POST: APIRoute = async ({ request, cookies, redirect }) => {
  const user = getSession(cookies);
  if (!user) return redirect('/');

  const form = await request.formData();
  const action = String(form.get('action') ?? '');
  const id = Number(form.get('card'));
  const card = Number.isInteger(id) ? getCard(user.userId, id) : undefined;
  if (!card) return redirect('/');

  let change: CardChange;
  if (action === 'pause' || action === 'resume') {
    setPaused(user.userId, id, action === 'pause');
    change = action === 'pause' ? 'paused' : 'resumed';
  } else if (action === 'delete') {
    deleteCard(user.userId, id);
    change = 'deleted';
  } else {
    return redirect('/');
  }

  const names = await memberNames();
  const title = cardTitle(card, (m) => names.get(m) ?? m);
  sendDm(user.userId, confirmation(change, title, card, user.name)).catch((e) => console.error('Confirmation DM failed:', e));
  return redirect(`/?done=${change}`);
};