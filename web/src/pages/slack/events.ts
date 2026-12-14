import type { APIRoute } from 'astro';
import { deleteUser } from '../../lib/db';
import { isFromSlack } from '../../lib/slack';

export const POST: APIRoute = async ({ request }) => {
  const body = await request.text();
  if (!isFromSlack(body, request.headers.get('x-slack-request-timestamp'), request.headers.get('x-slack-signature'))) {
    return new Response('bad signature', { status: 401 });
  }

  const payload = JSON.parse(body);

  if (payload.type === 'url_verification') {
    return new Response(payload.challenge, { headers: { 'Content-Type': 'text/plain' } });
  }

  const event = payload.event;
  if (payload.type === 'event_callback' && event?.type === 'tokens_revoked') {
    const userIds: string[] = event.tokens?.oauth ?? [];
    for (const id of userIds) deleteUser(id);
    console.log(`Slack tokens_revoked: removed ${userIds.length} user(s)`);
  }

  return new Response(null, { status: 200 });
};
