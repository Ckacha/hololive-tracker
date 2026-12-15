// @ts-check
import { defineConfig } from 'astro/config';

import node from '@astrojs/node';
import basicSsl from '@vitejs/plugin-basic-ssl';
import { SITE_URL } from './src/lib/env.ts';

// https://astro.build/config
export default defineConfig({
  // Every page renders on request, so pages can read the login cookie.
  output: 'server',
  security: {
    allowedDomains: SITE_URL ? [{ hostname: new URL(SITE_URL).hostname, protocol: 'https' }] : [],
  },
  adapter: node({
    mode: 'standalone'
  }),
  vite: {
    // Dev server runs on https://localhost:4321 with a self-signed cert,
    // because Slack rejects http:// redirect URLs. Production uses the real domain's cert.
    plugins: [basicSsl()]
  }
});
