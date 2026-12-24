// Checks the generated site: every internal link, image, video, font and anchor, and
// every URL of the old site (old-urls.json). Run after `pnpm generate`: `pnpm check`.
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { barDomain } from '../app/utils/bar-domain.mjs'
import { loadVars, resolveChart, typedByHand } from './vars.mjs'

const root = fileURLToPath(new URL('..', import.meta.url))
const out = join(root, '.output/public')
const base = process.env.NUXT_APP_BASE_URL || '/'
const origin = 'http://site.invalid'
// Links into this repository on GitHub are checked against the working tree.
// The repository's address is read from app/app.config.ts, its only copy.
const github = /url: '(https:\/\/github\.com\/[^']+)'/.exec(readFileSync(join(root, 'app/app.config.ts'), 'utf8'))[1]
const repo = new RegExp(`^${github}/blob/[^/]+/([^#?]+)`)
const errors = []
let checked = 0

const walk = dir => readdirSync(dir).flatMap((name) => {
  const path = join(dir, name)
  return statSync(path).isDirectory() ? walk(path) : [path]
})

/** The file a static host would send for this path, or undefined. */
function fileFor(pathname) {
  if (!pathname.startsWith(base)) return
  let file = join(out, decodeURIComponent(pathname.slice(base.length)))
  if (existsSync(file) && statSync(file).isDirectory()) file = join(file, 'index.html')
  return existsSync(file) ? file : undefined
}

const ids = new Map()
function hasAnchor(file, id) {
  if (!ids.has(file)) ids.set(file, new Set([...readFileSync(file, 'utf8').matchAll(/\sid="([^"]*)"/g)].map(m => m[1])))
  return ids.get(file).has(id)
}

function check(target, from, pageUrl) {
  checked++
  const inRepo = repo.exec(target)
  if (inRepo) {
    if (!existsSync(join(root, '..', inRepo[1]))) errors.push(`${from}: no such file in the repo: ${target}`)
    return
  }
  const url = new URL(target, origin + pageUrl)
  if (url.origin !== origin) return
  const file = fileFor(url.pathname)
  if (!file) return errors.push(`${from}: broken link ${target}`)
  const anchor = decodeURIComponent(url.hash.slice(1))
  if (anchor && file.endsWith('.html') && !hasAnchor(file, anchor)) errors.push(`${from}: missing anchor ${target}`)
}

const decode = s => s.replaceAll('&amp;', '&').replaceAll('&quot;', '"')
const files = walk(out)

for (const file of files) {
  const name = relative(out, file)
  const pageUrl = base + name.replace(/index\.html$/, '')
  if (file.endsWith('.html')) {
    const html = readFileSync(file, 'utf8').replace(/<script\b[^>]*>[\s\S]*?<\/script>/g, '')
    for (const [, tag, attrs] of html.matchAll(/<(a|img|source|track|video|link|script)\b([^>]*)>/g)) {
      for (const [, key, value] of attrs.matchAll(/\s(href|src|poster)="([^"]*)"/g)) {
        if (value.startsWith('data:') || value.startsWith('mailto:')) continue
        // Canonical and alternate links name the public address, not a file here.
        if (tag === 'link' && /rel="(canonical|alternate)"/.test(attrs) && key === 'href') continue
        check(decode(value), name, pageUrl)
      }
    }
  }
  if (file.endsWith('.css')) {
    for (const [, value] of readFileSync(file, 'utf8').matchAll(/url\(["']?([^"')]+)["']?\)/g)) {
      if (!value.startsWith('data:') && !value.startsWith('#')) check(value, name, base + name)
    }
  }
}

const oldUrls = JSON.parse(readFileSync(join(root, 'old-urls.json'), 'utf8'))
for (const old of oldUrls) {
  const file = fileFor(base + old.slice(1))
  if (!file) {
    errors.push(`old URL not served: ${base}${old.slice(1)}`)
    continue
  }
  const moved = /This page moved to <a href="([^"]+)"/.exec(readFileSync(file, 'utf8'))
  if (moved) check(decode(moved[1]), `redirect ${old}`, base)
}

// Shared facts are named, never typed (scripts/vars.mjs).
const vars = loadVars()
for (const name of walk(join(root, 'content')).filter(f => f.endsWith('.md'))) {
  errors.push(...typedByHand(readFileSync(name, 'utf8'), vars, relative(root, name)))
}

// Every chart cites a page that exists, and its bars start at zero.
for (const chart of readdirSync(join(root, 'charts')).filter(f => f.endsWith('.json'))) {
  const text = readFileSync(join(root, 'charts', chart), 'utf8')
  errors.push(...typedByHand(text, vars, `charts/${chart}`))
  const { source, rows, series } = JSON.parse(resolveChart(text, vars, `charts/${chart}`))
  const keys = series.map(s => s.key)
  const [from, to] = barDomain(rows, keys)
  if (from !== 0 || !rows.every(r => keys.every(k => r[k] >= 0 && r[k] <= to))) {
    errors.push(`charts/${chart}: bars must start at zero (values are numbers, none negative)`)
  }
  check(source.href.startsWith('/') ? base + source.href.slice(1) : source.href, `charts/${chart}`, base)
}

const pages = files.filter(f => f.endsWith('index.html')).length
if (errors.length) console.error([...new Set(errors)].join('\n'))
console.log(`${pages} pages and redirects, ${checked} links, ${oldUrls.length} old URLs: ${errors.length} problems`)
process.exit(errors.length ? 1 : 0)
