import type { APIRoute } from 'astro';
import { deletePushDevice, hasPushDevice, savePushDevice } from '../lib/db';
import { getSession } from '../lib/session';

const PUSH_HOSTS = /^(fcm\.googleapis\.com|([\w-]+\.)+(push\.services\.mozilla\.com|push\.apple\.com|notify\.windows\.com))$/;
// might be wrong but encryption keys should look like this for most push services 
//double check if it doesnt work
const KEY = /^[\w-]{20,100}={0,2}$/;

function isPushEndpoint(value: unknown): value is string {
  if (typeof value !== 'string' || value.length > 2000 || !URL.canParse(value)) return false;
  const url = new URL(value);
  return url.protocol === 'https:' && !url.port && PUSH_HOSTS.test(url.hostname);
}

export const POST: APIRoute = async ({ request, cookies }) => {
  const user = getSession(cookies);
  if (!user) return Response.json({ error: 'signed out' }, { status: 401 });

  const body = await request.json().catch(() => null);
  const endpoint = body?.device?.endpoint;
  if (!isPushEndpoint(endpoint)) return Response.json({ error: 'bad device' }, { status: 400 });

  if (body.action === 'save') {
    const { p256dh, auth } = body.device.keys ?? {};
    if (!KEY.test(p256dh) || !KEY.test(auth)) return Response.json({ error: 'bad device' }, { status: 400 });
    savePushDevice(user, { endpoint, p256dh, auth });
  } else if (body.action === 'remove') {
    deletePushDevice(user.userId, endpoint);
  } else if (body.action !== 'check') {
    return Response.json({ error: 'bad action' }, { status: 400 });
  }
  return Response.json({ on: hasPushDevice(user.userId, endpoint) });
};
