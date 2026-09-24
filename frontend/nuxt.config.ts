// Minimal ambient declaration for the Node.js global this config module
// runs under — the project has no @types/node dependency to pull in the
// full Node typings just for this one read.
declare const process: { env: Record<string, string | undefined> }

// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  modules: [
    '@nuxt/eslint',
    '@nuxt/ui',
    '@vueuse/nuxt'
  ],

  devtools: {
    enabled: true
  },

  css: ['~/assets/css/main.css'],

  runtimeConfig: {
    // Server-only: when true, /api/ops/snapshot serves the mock fixture
    // instead of proxying to the orchestrator. Overridable with NUXT_OPS_MOCK.
    opsMock: false,
    // Server-only: orchestrator base URL, reachable from inside the Nitro
    // server (compose service name in dev, e.g. http://orchestrator:8000).
    // Never sent to the browser. Falls back to NUXT_PUBLIC_API_BASE for
    // backward compatibility with older env files.
    apiBase: process.env.NUXT_API_BASE || process.env.NUXT_PUBLIC_API_BASE || 'http://localhost:8000',
    public: {
      // Orchestrator base URL used for browser-facing links (admin login,
      // django admin), reachable from the user's own machine — not the
      // compose-internal hostname.
      adminUrl: 'http://localhost:8000',
      // Browser-facing links to existing ops tools (Flower for Celery,
      // RabbitMQ's management UI for the broker). Empty string hides the
      // link — see ServiceTile's optional `href` prop.
      flowerUrl: process.env.NUXT_PUBLIC_FLOWER_URL || '',
      rabbitmqUrl: process.env.NUXT_PUBLIC_RABBITMQ_URL || ''
    }
  },

  routeRules: {
    '/api/**': {
      cors: true
    }
  },

  compatibilityDate: '2024-07-11',

  eslint: {
    config: {
      stylistic: {
        commaDangle: 'never',
        braceStyle: '1tbs'
      }
    }
  }
})
