#!/usr/bin/env node
/**
 * Writes the licence notices of the libraries that are compiled into the web
 * app, as one text file. The image build runs it, so that every copy of the
 * image carries the notices its libraries ask for.
 *
 * The list is the production dependency tree (the same one the license gate
 * checks) plus the build-time packages whose code or data also reaches the
 * browser: the icon sets, the icon component, the style framework and the
 * offline support. A package too many does no harm here; one too few would.
 *
 * Usage: node scripts/licenses/notices_frontend.mjs <frontend dir> <out.txt>
 */
import fs from 'node:fs'
import path from 'node:path'
import { walk } from './frontend_tree.mjs'

const app = path.resolve(process.argv[2] || 'services/nuxt3-shadcn')
const out = process.argv[3]
if (!out) {
  console.error('usage: notices_frontend.mjs <frontend dir> <out.txt>')
  process.exit(2)
}

/** devDependencies whose output is served to the browser. */
const ALSO_SERVED = ['@iconify-json/lucide', '@iconify-json/mdi', '@nuxt/icon', '@nuxtjs/tailwindcss', '@vite-pwa/nuxt']

const root = JSON.parse(fs.readFileSync(path.join(app, 'package.json'), 'utf8'))
const dev = Object.keys(root.devDependencies || {})
const roots = [...Object.keys(root.dependencies || {}), ...ALSO_SERVED.filter((name) => dev.includes(name))]
const { packages } = walk(app, roots)

const NOTICE_FILE = /^(licen[sc]e|copying|notice)([.-].*)?$/i

function noticesOf(dir) {
  return fs
    .readdirSync(dir, { withFileTypes: true })
    .filter((entry) => entry.isFile() && NOTICE_FILE.test(entry.name))
    .map((entry) => entry.name)
    .sort()
    .map((name) => fs.readFileSync(path.join(dir, name), 'utf8').replace(/\r\n/g, '\n').trimEnd())
}

const rule = '-'.repeat(78)
const lines = [
  'Libraries of the web app',
  '========================',
  '',
  `${packages.length} packages: what is compiled into the web app, and the tools that`,
  'build its icons, styles and offline support. Each keeps its own licence;',
  'the text each package ships with is repeated below.',
  '',
]
let without = 0
for (const p of packages) {
  lines.push(rule, `${p.name} ${p.version}`, `Licence: ${p.license}`, `https://www.npmjs.com/package/${p.name}/v/${p.version}`, '')
  const texts = noticesOf(p.dir)
  if (!texts.length) {
    without += 1
    lines.push('(The package ships no licence file; its licence is the one named above.)', '')
  }
  for (const text of texts) lines.push(text, '')
}
fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true })
fs.writeFileSync(out, lines.join('\n') + '\n')
console.log(`${out}: ${packages.length} packages, ${without} without a licence file of their own`)
