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
    public: {
      // Orchestrator base URL, reachable from inside the Nitro server
      // (compose service name in dev, e.g. http://orchestrator:8000).
      apiBase: 'http://localhost:8000'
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
