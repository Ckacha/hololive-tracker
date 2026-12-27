// @ts-check
import { defineConfig } from 'astro/config';

import node from '@astrojs/node';
import basicSsl from '@vitejs/plugin-basic-ssl';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { SITE_URL } from './src/lib/env.ts';

const cert = fileURLToPath(new URL('./.cert/localhost.crt', import.meta.url));
const key = fileURLToPath(new URL('./.cert/localhost.key', import.meta.url));
const hasCert = existsSync(cert) && existsSync(key);

// https://astro.build/config
export default defineConfig({
  output: 'server',
  security: {
    allowedDomains: SITE_URL ? [{ hostname: new URL(SITE_URL).hostname, protocol: 'https' }] : [],
  },
  adapter: node({
    mode: 'standalone'
  }),
  vite: {
    plugins: hasCert ? [] : [basicSsl()],
    server: hasCert ? { https: { cert, key } } : {},
  }
});
