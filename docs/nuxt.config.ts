import { joinURL } from 'ufo'
import { loadVars } from './scripts/vars.mjs'

// The docs have their own domain. A sub-path is set with NUXT_APP_BASE_URL.
const baseURL = process.env.NUXT_APP_BASE_URL || '/'

// Docus (docs theme) on Nuxt, generated as a fully static site.
// Nothing here is project specific: names and links live in app/app.config.ts,
// old URLs in redirects.json, pages in content/, chart numbers in charts/.
export default defineNuxtConfig({
  extends: ['docus'],

  modules: ['nuxt-charts', './modules/redirects', './modules/anchors', './modules/vars'],

  // Only the chart types the pages use, so the others never enter the build.
  nuxtCharts: { include: ['BarChart'] },

  compatibilityDate: '2025-07-15',

  app: { baseURL },
  appConfig: { header: { logo: { favicon: joinURL(baseURL, 'mark.svg') } } },

  // Fonts are self-hosted packages (app/assets/css/fonts.css).
  css: ['~/assets/css/fonts.css'],
  ui: { fonts: false },

  // No outside service at run time, and no server.
  devtools: { enabled: false },
  telemetry: false,
  docus: { assistant: { enabled: false } },
  mcp: { enabled: false },
  ogImage: { enabled: false },
  robots: { enabled: false },
  sitemap: { enabled: false },
  image: { provider: 'none' },
  icon: {
    provider: 'none',
    fallbackToApi: false,
    // Icons are bundled from the local @iconify-json packages. `pnpm check` and a
    // browser look catch a missing one: add its name to this list.
    clientBundle: {
      scan: true,
      includeCustomCollections: true,
      icons: [
        'lucide:arrow-down', 'lucide:arrow-left', 'lucide:arrow-right', 'lucide:arrow-up',
        'lucide:arrow-up-right', 'lucide:check', 'lucide:chevron-down', 'lucide:chevron-left',
        'lucide:chevron-right', 'lucide:chevron-up', 'lucide:chevrons-left',
        'lucide:chevrons-right', 'lucide:circle-alert', 'lucide:circle-check', 'lucide:circle-x',
        'lucide:copy', 'lucide:copy-check', 'lucide:ellipsis', 'lucide:external-link',
        'lucide:file', 'lucide:folder', 'lucide:folder-open', 'lucide:hash', 'lucide:info',
        'lucide:lightbulb', 'lucide:link', 'lucide:loader-circle', 'lucide:menu',
        'lucide:minus', 'lucide:monitor', 'lucide:moon', 'lucide:panel-left-close',
        'lucide:panel-left-open', 'lucide:play', 'lucide:plus', 'lucide:search', 'lucide:square-terminal',
        'lucide:sun', 'lucide:terminal', 'lucide:text-align-start', 'lucide:triangle-alert', 'lucide:x',
        'simple-icons:github'
      ]
    }
  },

  content: {
    build: {
      markdown: {
        // High contrast in light mode: the default theme is too pale on a light ground.
        highlight: { theme: { light: 'github-light-high-contrast', default: 'github-light-high-contrast', dark: 'material-theme-palenight' }, langs: ['bash', 'json', 'yaml', 'python', 'toml', 'sql', 'shell'] },
        toc: { depth: 3 },
        // Part of the content cache key, so a changed var re-parses the pages.
        ...{ vars: loadVars() }
      }
    }
  },

  nitro: {
    preset: 'static',
    // Docus writes page.html; folders with index.html keep the old "/page/" URLs working.
    prerender: { autoSubfolderIndex: true, failOnError: true }
  },

  typescript: { strict: true }
})
