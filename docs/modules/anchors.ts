import { defineNuxtModule } from '@nuxt/kit'

/**
 * Keeps the old anchors: removes the "_" Nuxt Content puts before ids that start with
 * a digit, and honours "## Title {#my-id}".
 */
export default defineNuxtModule({
  meta: { name: 'plain-anchors' },
  setup(_options, nuxt) {
    const clean = (id: string) => id.replace(/^_(?=\d)/, '')
    const renamed = new Map<string, string>()
    const walk = (node: unknown) => {
      if (!Array.isArray(node)) return
      const [tag, props, ...children] = node
      if (typeof tag === 'string' && /^h[2-6]$/.test(tag) && props?.id) {
        props.id = clean(props.id)
        const last = children.length - 1
        const own = typeof children[last] === 'string' && /\s*\{#([\w-]+)\}$/.exec(children[last])
        if (own) {
          node[last + 2] = children[last].slice(0, own.index)
          renamed.set(props.id, own[1]!)
          props.id = own[1]
        }
      }
      node.slice(2).forEach(walk)
    }
    type Link = { id: string, text?: string, children?: Link[] }
    const toc = (links: Link[] = []) => links.forEach((l) => {
      l.id = renamed.get(clean(l.id)) ?? clean(l.id)
      if ('text' in l) l.text = String(l.text).replace(/\s*\{#[\w-]+\}$/, '')
      toc(l.children)
    })
    type Parsed = { content: { body?: { value?: unknown[], toc?: { links?: Link[] } } } }
    // The hook is added by @nuxt/content, whose types a module does not see.
    const hook = nuxt.hook as unknown as (name: string, fn: (file: Parsed) => void) => void
    hook('content:file:afterParse', ({ content }) => {
      renamed.clear()
      content.body?.value?.forEach(walk)
      toc(content.body?.toc?.links)
    })
  }
})
