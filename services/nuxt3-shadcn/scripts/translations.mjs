/**
 * Lists the app's texts and what a language still lacks.
 *
 *   node scripts/translations.mjs                 how far each language is
 *   node scripts/translations.mjs sk              the texts missing in Slovak
 *   node scripts/translations.mjs sk components/batch   only from there
 *
 * Texts come from the templates (i18n/templates.ts) and from `tx('...')` in
 * scripts.
 */
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createJiti } from 'jiti'
import { babelParse, parse } from 'vue/compiler-sfc'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const jiti = createJiti(import.meta.url, { alias: { '@': root } })
const { translateTree } = await jiti.import('../i18n/templates.ts')
const { FINDER_FIELDS, FLAVOUR_FIELDS, textsOf } = await jiti.import('../lib/translateContent.ts')
const { FLAVOUR_SOURCES } = await jiti.import('../lib/flavours/data.ts')
const { MORE_FLAVOURS } = await jiti.import('../lib/flavours/more.ts')
const { DRINK_WHEELS } = await jiti.import('../lib/flavours/index.ts')
const { SERVER_TEXTS } = await jiti.import('../lib/translateServer.ts')
const { plainName } = await jiti.import('../lib/makeItMine/version.ts')
const { PRODUCT_WORDS } = await jiti.import('../lib/productWords.ts')
const { GOES_WITH_REASONS } = await jiti.import('../lib/goesWith.ts')
const { FINDER_CONTENT } = await jiti.import('../lib/flavours/finder.ts')

const SOURCES = ['app.vue', 'error.vue', 'components', 'composables', 'layouts', 'lib', 'pages', 'plugins', 'utils']

const filesIn = (path) => {
  if (/\.(vue|ts)$/.test(path)) return [path]
  return readdirSync(path, { withFileTypes: true }).flatMap((entry) =>
    entry.isDirectory() || /\.(vue|ts)$/.test(entry.name) ? filesIn(join(path, entry.name)) : []
  )
}

/**
 * Words the app looks up by value: `{0:t}` in a translation, what a recipe
 * stores as a word (an ingredient's type, form and use), the default schedule's
 * tasks, and the names the server gives a figure.
 */
const BY_VALUE = `
beer|cider|Fermenting|Archived|Packaging
fermentable|hop|yeast|misc|equipment|consumable|other|inventory
All Grain|Partial Mash|Extract|Infusion|Temperature|Decoction
Grain|Sugar|Dry Extract|Adjunct|Juice|Pellet|Leaf|Plug|Cryo|Dry|Liquid|Slant|Culture
Ale|Lager|Wheat|Wine|Champagne|Bittering|Aroma|Both
Boil|First Wort|Whirlpool|Dry Hop|Mash|Primary|Secondary|Bottling|Must|Stabilise
Spice|Fining|Water Agent|Water Treatment|Herb|Flavor|Nutrient|Enzyme|Stabiliser|Acid|Tannin|Other
Preparation Day|Sanitation & Cleaning|Water Collection|Brew Day|Must Day|Cleanup Day|Cold Crash|Kegging Prep|Kegging Day|Conditioning|Ready to Drink
Grain absorption and mash tun deadspace|Evaporation|Trub, chiller and hoses|Fermenter sludge and transfer
Left in the kettle (trub and hops)|Left in the fermenter (yeast and sludge)|Chiller, hoses and transfer|Hoses and transfer to packaging
Spilled (lifting the mash basket)|Boil-over|Spilled on the transfer|Spilled while packaging
Original gravity|Final gravity|Apparent attenuation|Bitterness|Colour|Fermented ABV|Final ABV
At the recipe's attenuation.|From the measured OG and ABV.|Assuming it ferments dry.|The gravity after back-sweetening.|The last reading since the back-sweetening.|The fermented ABV, and what has fermented since the back-sweetening.|The fermented ABV, thinned by what the back-sweetening added, and what has fermented since.
The recipe's FG: what its unfermentable sugar leaves.|No gravity was recorded before the back-sweetening.
The fermented ABV, thinned by what the back-sweetening added.|To the gravity before back-sweetening.
For the OG only: no volume recorded to compare.|For the post-boil volume against the planned one.
For the volume into the fermenter against the batch size.
boil time|batch size|boil size|efficiency|amount|time|colour|alpha acid|days of ageing
days of the first stage|days of the second stage|days of the third stage
brewing date|priming sugar|carbonation temperature|water of the mash steps|carbonation|pH
loss to trub and chiller|evaporation rate|lauter deadspace|tun volume|tun weight|tun specific heat|top up water
top up kettle|hop utilization|grain temperature|tun temperature|sparge temperature|step temperature
end temperature|step time|ramp time|calcium|magnesium|sodium|chloride|sulfate|bicarbonate
number of the category|OG of the style|FG of the style|IBU of the style|colour of the style
carbonation of the style|ABV of the style
`
  .trim()
  .split(/[|\n]/)

/** The first argument of every tx() in a script, and what plural() counts. */
const fromScript = (source, found) => {
  if (!/\b(tx|plural)\(/.test(source)) return
  const visit = (node) => {
    if (!node || typeof node !== 'object') return
    if (Array.isArray(node)) return node.forEach(visit)
    if (node.type === 'CallExpression' && node.callee.name === 'tx') {
      const read = (value) => {
        if (value?.type === 'StringLiteral') found(value.value)
        if (value?.type === 'TemplateLiteral' && !value.expressions.length) found(value.quasis[0].value.cooked)
        if (value?.type === 'ConditionalExpression') [value.consequent, value.alternate].forEach(read)
      }
      read(node.arguments[0])
    }
    if (node.type === 'CallExpression' && node.callee.name === 'plural') {
      const [, one, many] = node.arguments
      if (one?.type === 'StringLiteral') found(`{0} ${many?.value ?? `${one.value}s`}`)
    }
    for (const key of Object.keys(node)) if (!['loc', 'start', 'end'].includes(key)) visit(node[key])
  }
  visit(babelParse(source, { sourceType: 'module', plugins: ['typescript'] }).program.body)
}

/** The content of the flavour wheels, by the file it is in. */
const FLAVOUR_CONTENT = {
  'lib/flavours/data.ts': FLAVOUR_SOURCES,
  'lib/flavours/more.ts': MORE_FLAVOURS,
  ...Object.fromEntries(Object.entries(DRINK_WHEELS).map(([drink, wheel]) => [`lib/flavours/wheels/${drink}.ts`, wheel])),
}

/**
 * What a language may add to the flavour wheels: a short name for a narrow
 * segment, and more words to find a flavour by, with commas. Never missing.
 */
export const OPTIONAL = new Set([
  ...[FLAVOUR_SOURCES, ...Object.values(DRINK_WHEELS)].flat().flatMap((source) => [
    `${source.name}##short`,
    ...source.groups.map((group) => `${group.name}##short`),
  ]),
  ...[...FLAVOUR_SOURCES.flatMap((source) => source.groups.flatMap((group) => group.flavours)), ...MORE_FLAVOURS].flatMap(
    (flavour) => [`${flavour.name}##short`, `${flavour.key}##synonyms`]
  ),
])

/**
 * What "Make it mine" says about an ingredient and its replacements. The words
 * are the server's table; a colour in brackets is not shown.
 */
const EQUIVALENTS = '../backend/modules/make_it_mine/equivalents.json'
const equivalentTexts = () => {
  const { fermentables, hops, yeasts, miscs } = JSON.parse(readFileSync(join(root, EQUIVALENTS), 'utf8'))
  return [
    ...[...fermentables, ...miscs].map(({ name }) => plainName(name)),
    ...fermentables.map(({ role }) => role),
    ...[...hops, ...yeasts, ...miscs].map(({ note, family }) => note ?? family),
    ...[fermentables, hops, yeasts, miscs].flat().flatMap(({ swaps }) => (swaps ?? []).map(({ note }) => note)),
  ].filter(Boolean)
}

let collected = null
/** Every text of the app, with the files that show it. Read once: the Vue parser keeps the tree this changes. */
export const collectTexts = () => (collected ??= readTexts())

const readTexts = () => {
  const texts = new Map(BY_VALUE.map((word) => [word, new Set()]))
  for (const [file, content] of Object.entries(FLAVOUR_CONTENT)) {
    for (const text of textsOf(content, FLAVOUR_FIELDS)) texts.set(text, (texts.get(text) ?? new Set()).add(file))
  }
  for (const text of textsOf(FINDER_CONTENT, FINDER_FIELDS)) texts.set(text, new Set(['lib/flavours/finder.ts']))
  for (const text of SERVER_TEXTS) texts.set(text, new Set(['lib/translateServer.ts']))
  for (const word of PRODUCT_WORDS) texts.set(`${word}##product`, new Set(['lib/productWords.ts']))
  for (const text of equivalentTexts()) texts.set(text, (texts.get(text) ?? new Set()).add(EQUIVALENTS))
  for (const reason of GOES_WITH_REASONS) texts.set(reason, new Set(['lib/goesWith.ts']))
  for (const file of SOURCES.flatMap((source) => filesIn(join(root, source)))) {
    const found = (text) => texts.set(text, (texts.get(text) ?? new Set()).add(relative(root, file)))
    const source = readFileSync(file, 'utf8')
    if (file.endsWith('.ts')) {
      fromScript(source, found)
      continue
    }
    const { descriptor } = parse(source, { ignoreEmpty: false })
    if (descriptor.template?.ast) translateTree(descriptor.template.ast, found)
    // plural() in a template: its nouns are literals there too.
    for (const [call] of (descriptor.template?.content ?? '').matchAll(/\bplural\([^\n]*?'[^']+'(, '[^']+')?\)/g)) {
      const [one, many] = [...call.matchAll(/'([^']+)'/g)].slice(-2).map((word) => word[1])
      found(`{0} ${many ?? `${one}s`}`)
    }
    // And tx() written out there, for a word with a meaning after ##.
    for (const [, text] of (descriptor.template?.content ?? '').matchAll(/(?<![$\w])tx\('([^'\\]+)'/g)) found(text)
    for (const script of [descriptor.script, descriptor.scriptSetup]) if (script) fromScript(script.content, found)
  }
  return texts
}

export const readCatalogue = (code) =>
  JSON.parse(readFileSync(join(root, 'public/locales', `${code}.json`), 'utf8'))

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [code, only] = process.argv.slice(2)
  const texts = collectTexts()
  if (code) {
    const known = readCatalogue(code)
    const missing = [...texts].filter(
      ([text, files]) => !(text in known) && (!only || [...files].some((file) => file.startsWith(only)))
    )
    console.log(JSON.stringify(Object.fromEntries(missing.map(([text]) => [text, ''])), null, 2))
  } else {
    for (const file of readdirSync(join(root, 'public/locales'))) {
      const known = readCatalogue(file.replace('.json', ''))
      const done = [...texts.keys()].filter((text) => text in known).length
      console.log(`${file}: ${done} of ${texts.size} texts`)
    }
  }
}
