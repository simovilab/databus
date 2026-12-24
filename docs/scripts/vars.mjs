// Shared facts. `vars` in media/media.yaml is their only copy: the media kit reads them
// as {{name}}, pages as {{ name }}, charts as "var:name". Used by modules/vars.ts
// (build) and scripts/check-site.mjs (`pnpm check`).
import { readFileSync } from 'node:fs'
import { parse } from 'yaml'

export function loadVars() {
  return parse(readFileSync(new URL('../media/media.yaml', import.meta.url), 'utf8')).vars
}

// Fenced blocks and inline code are code samples: never touched.
const CODE = /(^[ \t]*(?:```|~~~)[\s\S]*?^[ \t]*(?:```|~~~)[^\n]*$|`[^`\n]*`)/m
const prose = (text, fn) => text.split(CODE).map((part, i) => (i % 2 ? part : fn(part))).join('')

function get(vars, name, where) {
  if (!(name in vars)) throw new Error(`${where}: unknown var "${name}" (see vars in docs/media/media.yaml)`)
  return vars[name]
}

export function resolveText(text, vars, where) {
  return prose(text, part => part.replace(/\{\{\s*(\w+)\s*\}\}/g, (_, name) => String(get(vars, name, where))))
}

/** A string that is just "var:name" becomes the number; its unit must be the chart's. */
export function resolveChart(json, vars, where) {
  const { unit } = JSON.parse(json)
  return JSON.stringify(JSON.parse(json, (_, value) => {
    if (typeof value !== 'string') return value
    const ref = /^var:(\w+)$/.exec(value)
    if (!ref) return resolveText(value, vars, where)
    const found = String(get(vars, ref[1], where))
    const number = /^([+-]?\d+(?:\.\d+)?)(?: (.+))?$/.exec(found)
    if (!number) return found
    if (number[2] && number[2] !== unit) throw new Error(`${where}: ${ref[1]} is in "${number[2]}", the chart in "${unit}"`)
    return Number(number[1])
  }))
}

const escape = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** How a var looks when somebody types it instead of naming it. */
function pattern(name, value) {
  const [, number, unit] = /^([+-]?\d+(?:\.\d+)?)(?: (\D+))?$/.exec(value) ?? []
  // Text with a digit (a study's name): the text itself.
  if (!number) return /\d/.test(value) ? escape(value) : undefined
  // A decimal is distinctive. A whole number counts only next to what it counts.
  if (number.includes('.')) return `(?<![\\d.])${escape(number)}(?!\\d)`
  const word = name.split('_').at(-1)
  const n = escape(number)
  return unit
    ? `${word}[^|\\n]{0,20}?(?<![\\d.])${n}(?![\\d.])`
    : `(?<![\\d.])${n}[- ](?:(?:held-out|live) )?${word.replace(/s$/, '')}`
}

export function typedByHand(text, vars, where) {
  const errors = []
  prose(text, (part) => {
    for (const [name, value] of Object.entries(vars)) {
      const source = pattern(name, String(value))
      // Line breaks inside a sentence count as spaces.
      if (source && new RegExp(source, 'i').test(part.replace(/(?<!\n)\n(?!\n)/g, ' '))) {
        errors.push(`${where}: "${value}" is typed by hand; use the var ${name}`)
      }
    }
    return part
  })
  return errors
}
