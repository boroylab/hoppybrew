/** The words on a solid green, orange or red badge are in that colour's own label colour. */
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, it } from 'vitest'
import { labelContrast } from './classColours'

const root = join(import.meta.dirname, '..', '..')
const files = ['components', 'pages'].flatMap((folder) =>
  readdirSync(join(root, folder), { recursive: true, encoding: 'utf8' })
    .filter((name) => name.endsWith('.vue'))
    .map((name) => join(folder, name))
)

it('no badge leaves the words on a solid colour to chance', () => {
  const bare = files.flatMap((file) =>
    [...readFileSync(join(root, file), 'utf8').matchAll(/<Badge\b(?:[^>"]|"[^"]*")*>/g)].flatMap(([tag]) =>
      (tag.match(/["'][^"']*\bbg-(?:good|warn|bad)(?![\w/-])[^"']*["']/g) ?? [])
        .filter((classes) => !/text-(good|warn|bad)-foreground/.test(classes))
        .map((classes) => `${file}: ${classes}`)
    )
  )
  expect(bare).toEqual([])
})

it('those label colours read at 4.5:1', () => {
  for (const theme of ['light', 'dark'] as const) {
    for (const name of ['good', 'warn', 'bad']) {
      expect(labelContrast(`bg-${name} text-${name}-foreground`, theme), `${name} ${theme}`).toBeGreaterThanOrEqual(4.5)
    }
  }
})
