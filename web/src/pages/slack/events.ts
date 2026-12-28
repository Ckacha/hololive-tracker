import type { APIRoute } from 'astro';
import { deleteUser, getStats } from '../../lib/db';
import { disconnectGoogle } from '../../lib/google';
import { NOT_HELP_TEXT, helpText, isFromSlack, isHelpRequest, isStatsRequest, isTransferRequest, requestTransfer, sendDm, statsText } from '../../lib/slack';

async function replyTo(text: string, userId: string): Promise<string> {
  if (isTransferRequest(text, userId)) return requestTransfer();
  if (isStatsRequest(text)) return statsText(getStats());
  return isHelpRequest(text) ? helpText() : NOT_HELP_TEXT;
}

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
    replyTo(event.text ?? '', event.user).then((reply) => sendDm(event.user, reply)).catch((e) => console.error('DM reply failed:', e));
  }

  if (payload.type === 'event_callback' && event?.type === 'tokens_revoked') {
    const userIds: string[] = event.tokens?.oauth ?? [];
    for (const id of userIds) {
      await disconnectGoogle(id).catch((e) => console.error('Google Calendar cleanup failed:', e));
      deleteUser(id);
    }
    console.log(`Slack tokens_revoked: removed ${userIds.length} user(s)`);
  }

  return new Response(null, { status: 200 });
};
