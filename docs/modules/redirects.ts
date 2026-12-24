import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { defineNuxtModule } from '@nuxt/kit'
import { joinURL } from 'ufo'

/**
 * Keeps old URLs alive on a static host: for each entry in redirects.json
 * ({ "old/path": "/new/path" or "https://..." }) writes old/path/index.html.
 */
export default defineNuxtModule({
  meta: { name: 'static-redirects' },
  setup(_options, nuxt) {
    nuxt.hook('nitro:init', (nitro) => {
      nitro.hooks.hook('prerender:done', async () => {
        const map: Record<string, string> = JSON.parse(await readFile(join(nuxt.options.rootDir, 'redirects.json'), 'utf8'))
        for (const [from, to] of Object.entries(map)) {
          const dir = join(nitro.options.output.publicDir, from)
          const file = join(dir, 'index.html')
          if (existsSync(file)) throw new Error(`redirects.json: ${from} would overwrite a page`)
          const url = to.startsWith('/') ? joinURL(nuxt.options.app.baseURL, to) : to
          await mkdir(dir, { recursive: true })
          await writeFile(file, `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Moved</title>
<link rel="canonical" href="${url}">
<script>var u=${JSON.stringify(url)},i=u.indexOf('#');location.replace(location.hash&&i<0?u+location.hash:u)</script>
<noscript><meta http-equiv="refresh" content="0; url=${url}"></noscript>
</head><body><p>This page moved to <a href="${url}">${url}</a>.</p></body></html>
`)
        }
      })
    })
  }
})
