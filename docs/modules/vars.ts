import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { addVitePlugin, defineNuxtModule } from '@nuxt/kit'
import { loadVars, resolveChart, resolveText } from '../scripts/vars.mjs'

/** Puts the shared facts (media/media.yaml, vars) into pages and charts at build time. */
export default defineNuxtModule({
  meta: { name: 'shared-vars' },
  setup(_options, nuxt) {
    const vars = loadVars()
    const root = nuxt.options.rootDir
    // All files are resolved once up front: an unknown name stops the build here
    // (an error thrown inside a content hook would only be logged).
    for (const [dir, ext, resolve] of [['content', '.md', resolveText], ['charts', '.json', resolveChart]] as const) {
      for (const name of readdirSync(join(root, dir), { recursive: true, encoding: 'utf8' })) {
        if (name.endsWith(ext)) resolve(readFileSync(join(root, dir, name), 'utf8'), vars, `${dir}/${name}`)
      }
    }

    type Parsing = { file: { body: string, id: string } }
    const hook = nuxt.hook as unknown as (name: string, fn: (ctx: Parsing) => void) => void
    hook('content:file:beforeParse', ({ file }) => {
      if (file.id.endsWith('.md')) file.body = resolveText(file.body, vars, file.id)
    })

    addVitePlugin({
      name: 'shared-vars',
      enforce: 'pre',
      transform(code, id) {
        if (/\/charts\/[^/]+\.json$/.test(id)) return { code: resolveChart(code, vars, id), map: null }
      }
    })
  }
})
