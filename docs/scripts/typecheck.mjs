// `nuxt typecheck`, failing only on errors in this project. Docus 5.15 ships a few
// type errors in features these docs turn off (sitemap, social images).
import { spawnSync } from 'node:child_process'

const run = spawnSync('pnpm', ['exec', 'nuxt', 'typecheck'], { encoding: 'utf8' })
const errors = `${run.stdout}${run.stderr}`.split('\n').filter(line => /error TS\d+/.test(line))
const ours = errors.filter(line => !line.startsWith('node_modules/'))

if (ours.length) console.error(ours.join('\n'))
console.log(`typecheck: ${ours.length} errors here, ${errors.length - ours.length} upstream (ignored)`)
// A failure without any reported error is a broken run, not a pass.
process.exit(ours.length || (run.status && !errors.length) ? 1 : 0)
