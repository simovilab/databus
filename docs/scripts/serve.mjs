// Serves the generated site under its base URL, the way a static host would.
//   node scripts/serve.mjs [port]
import { createReadStream } from 'node:fs'
import { stat } from 'node:fs/promises'
import { createServer } from 'node:http'
import { extname, join, normalize } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../.output/public', import.meta.url))
const base = process.env.NUXT_APP_BASE_URL || '/'
const types = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.woff2': 'font/woff2', '.wasm': 'application/wasm', '.mp4': 'video/mp4', '.vtt': 'text/vtt',
  '.pdf': 'application/pdf', '.md': 'text/markdown; charset=utf-8', '.txt': 'text/plain'
}

export function serve(port = 0) {
  const server = createServer(async (req, res) => {
    const path = decodeURIComponent(new URL(req.url, 'http://x').pathname)
    if (path + '/' === base) return res.writeHead(301, { location: base }).end()
    if (!path.startsWith(base)) return res.writeHead(404).end('outside base')
    let file = join(root, normalize('/' + path.slice(base.length)))
    let info = await stat(file).catch(() => null)
    if (info?.isDirectory()) {
      file = join(file, 'index.html')
      info = await stat(file).catch(() => null)
    }
    const found = Boolean(info)
    if (!found) {
      file = join(root, '404.html')
      info = await stat(file)
    }
    const headers = { 'content-type': types[extname(file)] || 'application/octet-stream' }
    const range = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range || '')
    const start = range ? Number(range[1]) : 0
    const end = range && range[2] ? Number(range[2]) : info.size - 1
    if (range) headers['content-range'] = `bytes ${start}-${end}/${info.size}`
    res.writeHead(found ? (range ? 206 : 200) : 404, { ...headers, 'accept-ranges': 'bytes', 'content-length': end - start + 1 })
    createReadStream(file, { start, end }).pipe(res)
  })
  return new Promise(resolve => server.listen(port, '127.0.0.1', () => resolve(server)))
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const server = await serve(Number(process.argv[2]) || 4173)
  console.log(`http://127.0.0.1:${server.address().port}${base}`)
}
