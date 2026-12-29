/** The product search's words are the server's: a new one there needs a translation here. */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { setLanguage } from '@/lib/translate'
import { PRODUCT_WORDS, productWord } from '@/lib/productWords'

const modules = resolve(__dirname, '../../../backend/modules')
const words = readFileSync(`${modules}/product_words.py`, 'utf8')
const tree = readFileSync(`${modules}/product_taxonomy.py`, 'utf8')
const between = (source: string, start: string, end: string) => {
  const from = source.indexOf(start)
  expect(from, start).toBeGreaterThan(-1)
  return source.slice(from, source.indexOf(end, from))
}

describe('the words of the product search', () => {
  it('are the ones the server uses', () => {
    const kinds = between(words, 'KINDS: Dict', '\n}\n')
    const properties = between(words, 'PROPERTIES: Dict', '\n}\n')
    const theirs = [
      ...[...kinds.matchAll(/^ {4}"[\w]+": \(\s*"([^"]+)"/gm)].map((found) => found[1]!),
      ...[...properties.matchAll(/^ {4}"[\w]+": \(\s*"([^"]+)"/gm)].map((found) => found[1]!),
      // A value is written with a capital or a figure, and its words with small letters.
      ...[...properties.matchAll(/"([A-Z][^"|]*)":/g)].map((found) => found[1]!),
    ]
    expect(theirs.length).toBeGreaterThan(120)
    expect(theirs.filter((word) => !PRODUCT_WORDS.includes(word))).toEqual([])
    // Ours are all theirs too, or a category of the tree.
    const said = [words, tree, readFileSync(`${modules}/product_search.py`, 'utf8')].join('\n')
    expect(PRODUCT_WORDS.filter((word) => !said.includes(`"${word}"`))).toEqual([])
    expect(new Set(PRODUCT_WORDS).size).toBe(PRODUCT_WORDS.length)
  })

  it('have the categories of the tree', () => {
    const categories = between(tree, 'TREE', '\n)\n')
    const labels = [...categories.matchAll(/\("[a-z-]+", "([^"]+)"/g)].map((found) => found[1]!)
    expect(labels.length).toBeGreaterThan(50)
    expect(labels.filter((label) => !PRODUCT_WORDS.includes(label))).toEqual([])
  })
})

describe('productWord', () => {
  afterEach(() => setLanguage('en'))

  it('is the word in the chosen language, and a size with its decimal comma', () => {
    expect(productWord('Beer side')).toBe('Beer side')
    setLanguage('sk', { 'Beer side##product': 'Na pivo', Glass: 'Sklenené' })
    expect(productWord('Beer side')).toBe('Na pivo')
    // The word of another place is not used.
    expect(productWord('Glass')).toBe('Glass')
    expect(productWord('9.5 mm')).toBe('9,5 mm')
  })
})
