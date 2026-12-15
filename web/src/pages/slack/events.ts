import type { APIRoute } from 'astro';
import { deleteUser } from '../../lib/db';
import { NOT_HELP_TEXT, helpText, isFromSlack, isHelpRequest, sendDm } from '../../lib/slack';

export const POST: APIRoute = async ({ request }) => {
  const body = await request.text();
  if (!isFromSlack(body, request.headers.get('x-slack-request-timestamp'), request.headers.get('x-slack-signature'))) {
    return new Response('bad signature', { status: 401 });
  }

  const payload = JSON.parse(body);

  if (payload.type === 'url_verification') {
    return new Response(payload.challenge, { headers: { 'Content-Type': 'text/plain' } });
  }

  if (request.headers.get('x-slack-retry-num')) return new Response(null, { status: 200 });

  const event = payload.event;
  const isUserDm =
    event?.type === 'message' && event.channel_type === 'im' && !event.bot_id && !event.subtype && event.user;
  if (payload.type === 'event_callback' && isUserDm) {
    const reply = isHelpRequest(event.text ?? '') ? helpText() : NOT_HELP_TEXT;
    sendDm(event.user, reply).catch((e) => console.error('DM reply failed:', e));
  }

  if (payload.type === 'event_callback' && event?.type === 'tokens_revoked') {
    const userIds: string[] = event.tokens?.oauth ?? [];
    for (const id of userIds) deleteUser(id);
    console.log(`Slack tokens_revoked: removed ${userIds.length} user(s)`);
  }

  return new Response(null, { status: 200 });
};
