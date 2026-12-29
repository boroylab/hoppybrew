/**
 * The server's sentences are matched word for word, so one that changes there
 * would go back to English without anybody noticing.
 */
import { readFileSync, readdirSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { setLanguage } from '@/lib/translate'
import { SERVER_TEXTS, fromServer } from '@/lib/translateServer'

const backend = resolve(__dirname, '../../../backend')

const pythonIn = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    if (entry.isDirectory()) return /^(tests|alembic|migrations|__pycache__|\.venv|venv)$/.test(entry.name) ? [] : pythonIn(join(dir, entry.name))
    return entry.name.endsWith('.py') ? [readFileSync(join(dir, entry.name), 'utf-8')] : []
  })

describe('the server texts', () => {
  // A sentence over two lines is two literals next to each other.
  const source = pythonIn(backend).join('\n').replace(/\\"/g, '"').replace(/"\s*\n?\s*(?:\+\s*)?f?"/g, '')

  /** What the code puts together: these are looked for piece by piece. */
  const PIECED: Record<string, string[]> = {
    '{0}: {1} °C above plan': ['°C {direction} plan', '"above" if'],
    '{0}: {1} °C below plan': ['°C {direction} plan', 'else "below"'],
    '{0} °C measured, target {1} °C ({2}).': [' °C measured, target ', ' ({view[\'step\'][\'name\']})'],
    '{0} °C measured, target {1} °C.': [' °C measured, target '],
    '{0} stock items expired or expiring within 30 days': [' stock item{', ' expired or expiring within 30 days'],
    '{0} stock item expired or expiring within 30 days': [' stock item{', ' expired or expiring within 30 days'],
    'planned for {0}, {1} days ago. Start the brew day, give it a new date, or delete it if you will not brew it.': ['"planned for"', ' days ago. ', '"Start the brew day, give it a new date, or delete it if you will not brew it.'],
    'brewed {0}, {1} days ago. Move it on to where it is now. Once it is complete, you can archive it.': ['"brewed"', ' days ago. ', '"Move it on to where it is now. Once it is complete, you can archive it.'],
  }

  it.each(SERVER_TEXTS)('are what the backend writes: %s', (text) => {
    for (const part of PIECED[text] ?? text.split(/\{\d+(?::t)?\}/)) expect(source.includes(part), part).toBe(true)
  })

  it('hold every note under an as-brewed figure', () => {
    const notes = readFileSync(join(backend, 'modules/as_brewed.py'), 'utf-8')
      .replace(/"{3}[\s\S]*?"{3}/g, '')
      .replace(/^\s*#.*$/gm, '')
      .replace(/"\s*\n\s*"/g, '')
      .matchAll(/(?<!f)"([A-Z][^"\n]+\.)"/g)
    const said = [...notes].map((one) => one[1])
    expect(said.length).toBeGreaterThan(10)
    expect(said.filter((one) => !SERVER_TEXTS.includes(one!))).toEqual([])
  })

  it('are listed once', () => {
    expect(new Set(SERVER_TEXTS).size).toBe(SERVER_TEXTS.length)
  })
})

describe('fromServer', () => {
  afterEach(() => setLanguage('en'))

  it('is the sentence itself in English, and for one it does not know', () => {
    expect(fromServer('iSpindel has stopped reporting')).toBe('iSpindel has stopped reporting')
    expect(fromServer('Something new')).toBe('Something new')
    expect(fromServer('')).toBe('')
  })

  it('translates the sentence round its values, and a value that is one of its own', () => {
    setLanguage('sk', {
      'Last reading {0}. Check the battery and the Wi-Fi.': 'Posledné meranie {0}. Skontroluj batériu a Wi-Fi.',
      '{0} h ago': 'pred {0} h',
      '{0:t} is overdue': '{0:t}: po termíne',
      'Cleanup Day': 'Upratovanie',
      '{0} stock items expired or expiring within 30 days': { one: '{0} položka', few: '{0} položky', other: '{0} položiek' },
    })
    expect(fromServer('Last reading 3 h ago. Check the battery and the Wi-Fi.')).toBe('Posledné meranie pred 3 h. Skontroluj batériu a Wi-Fi.')
    expect(fromServer('Cleanup Day is overdue')).toBe('Upratovanie: po termíne')
    expect(fromServer('4 stock items expired or expiring within 30 days')).toBe('4 položky')
  })

  it('says in the chosen language which figure of a BeerXML file was not read', () => {
    setLanguage('sk', {
      '{0}: could not read the {1:t} "{2}", so it is left empty.': '{0}: {1:t} „{2}“ sa nepodarilo prečítať.',
      'boil time': 'dĺžka chmeľovaru',
    })
    expect(fromServer('House Pale: could not read the boil time "60-90", so it is left empty.')).toBe(
      'House Pale: dĺžka chmeľovaru „60-90“ sa nepodarilo prečítať.'
    )
  })

  it('says in Slovak and Czech what an import left alone (#452)', () => {
    const said = (code: 'sk' | 'cs') => {
      setLanguage(code, JSON.parse(readFileSync(resolve(__dirname, `../../public/locales/${code}.json`), 'utf-8')))
      return [
        "Batch #12 'Test' is already imported; left unchanged",
        "Failed to import recipe 'Test': Recipe with this name already exists",
        "Failed to import recipe 'Test': it could not be saved.",
        'Inventory already imported, left unchanged and its stock not counted again: 1 fermentables, 3 hops, 5 miscs',
      ].map((text) => fromServer(text).replace(/\u00A0/g, ' '))
    }
    expect(said('sk')).toEqual([
      'Várka č. 12 „Test“ už je importovaná; zostáva, ako bola',
      'Recept „Test“ sa neimportoval: Recept s týmto názvom už existuje',
      'Recept „Test“ sa neimportoval: nepodarilo sa ho uložiť.',
      'Zásoby už boli importované; zostávajú, ako boli, a ich množstvo sa nezapočítalo znova: 1 slad alebo cukor, 3 chmele a 5 prísad',
    ])
    expect(said('cs')).toEqual([
      'Várka č. 12 „Test“ už je importovaná; zůstává, jak byla',
      'Recept „Test“ se neimportoval: Recept s tímto názvem už existuje',
      'Recept „Test“ se neimportoval: nepodařilo se ho uložit.',
      'Zásoby už byly importované; zůstávají, jak byly, a jejich množství se nezapočítalo znovu: 1 slad nebo cukr, 3 chmele a 5 přísad',
    ])
  })

  it('writes a day as the app does, and counts the days of an old reading (#457)', () => {
    const texts = [
      'planned for 2026-11-03, 54 days ago. Start the brew day, give it a new date, or delete it if you will not brew it.',
      'The packaging date (2026-11-03) is before the brew date (2026-11-04).',
      'The last gravity reading is 4 days old. It was 1.012, and about 1.010 was expected. Measure again first: if fermentation has not finished, bottles can burst and a keg builds up pressure.',
    ]
    setLanguage('en')
    expect(fromServer(texts[0]!)).toMatch(/^planned for 3 Nov 2026, 54 days ago/)
    expect(fromServer(texts[1]!)).toBe('The packaging date (3 Nov 2026) is before the brew date (4 Nov 2026).')
    for (const [code, days, figures] of [['sk', '4 dni', '1,012'], ['cs', '4 dny', '1,012']] as const) {
      setLanguage(code, JSON.parse(readFileSync(resolve(__dirname, `../../public/locales/${code}.json`), 'utf-8')))
      expect(fromServer(texts[0]!)).not.toContain('2026-11-03')
      expect(fromServer(texts[1]!)).not.toMatch(/2026-11/)
      expect(fromServer(texts[2]!)).toContain(days)
      expect(fromServer(texts[2]!)).toContain(figures)
    }
  })

  it('is in Slovak and Czech for what a brewer is refused', () => {
    for (const code of ['sk', 'cs'] as const) {
      const words = JSON.parse(readFileSync(resolve(__dirname, `../../public/locales/${code}.json`), 'utf-8'))
      expect(SERVER_TEXTS.filter((text) => !(text in words)), code).toEqual([])
      setLanguage(code, words)
      for (const said of [
        'Too many failed sign-in attempts. Wait 5 minutes and try again.',
        'Too many failed sign-in attempts. Wait a minute and try again.',
        'This item was already received on 2026-12-20 and its purchase is on the stock ledger, so it cannot be received again.',
        'Pilsner malt is counted in kg, and an amount in pcs cannot be converted to that. Enter the amount in kg.',
        'Recipe with this name already exists',
        'Batch is already in conditioning status',
        'This batch is in another phase now: complete. What was packaged can only be saved while it is fermenting or conditioning. Nothing was saved. Load the page again.',
        'The AI provider cannot be reached.',
      ]) {
        const shown = fromServer(said)
        expect(shown).not.toBe(said)
        expect(shown).not.toMatch(/\{\d|minutes|a minute|conditioning/)
      }
    }
  })

  it('counts what an account owns in the chosen language', () => {
    const said = 'anna owns 36 recipes, 2 batches and 1 mash profile. Choose who gets them, or deactivate this account instead of deleting it.'
    expect(fromServer(said)).toBe(said)
    // A list may have a no-break space after its "a".
    const shown = () => fromServer(said).replace(/\u00A0/g, ' ')
    setLanguage('cs', JSON.parse(readFileSync('public/locales/cs.json', 'utf8')))
    expect(shown()).toContain('Co patří účtu anna: 36 receptů, 2 várky a 1 rmutovací profil. ')
    setLanguage('sk', JSON.parse(readFileSync('public/locales/sk.json', 'utf8')))
    expect(shown()).toContain('36 receptov, 2 várky a 1 rmutovací profil. ')
  })

  it('leaves a name alone that happens to be a word of the server', () => {
    setLanguage('cs', { Equipment: 'Vybavení', '{0} has stopped reporting': '{0} přestal hlásit' })
    expect(fromServer('Equipment')).toBe('Vybavení')
    expect(fromServer('Equipment has stopped reporting')).toBe('Equipment přestal hlásit')
  })
})
