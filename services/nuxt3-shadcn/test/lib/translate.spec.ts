import { afterEach, describe, expect, it, vi } from 'vitest'
import { runInThisContext } from 'node:vm'
import { LANGUAGE_BOOT_SCRIPT, LANGUAGE_KEY, setLanguage, shownFigure, storedLanguage, tx, uiLocale } from '@/lib/translate'
import { plural } from '@/lib/plural'

afterEach(() => {
  setLanguage('en')
  localStorage.clear()
  delete window.__hoppybrewLanguage
  vi.unstubAllGlobals()
})

describe('tx', () => {
  it('is the English text with its values, without a catalogue', () => {
    expect(tx('Saved')).toBe('Saved')
    expect(tx('{0} of {1}', [2, 5])).toBe('2 of 5')
    expect(tx('Kept{0}', [null])).toBe('Kept')
  })

  it('uses the catalogue, and English for what it does not have', () => {
    setLanguage('sk', { Save: 'Uložiť', '{0} of {1}': '{1}, zobrazené: {0}' })
    expect(tx('Save')).toBe('Uložiť')
    expect(tx('{0} of {1}', [2, 5])).toBe('5, zobrazené: 2')
    expect(tx('Cancel')).toBe('Cancel')
    expect(tx('constructor')).toBe('constructor')
  })

  it('picks the plural form of the language', () => {
    setLanguage('sk', { '{0} batches': { one: '{0} várka', few: '{0} várky', many: '{0} várky', other: '{0} várok' } })
    expect([1, 3, 5, 0].map((n) => plural(n, 'batch', 'batches'))).toEqual(['1 várka', '3 várky', '5 várok', '0 várok'])
    expect(plural(1, 'recipe')).toBe('1 recipe')
  })

  it('looks a value up only where the translation asks for it', () => {
    setLanguage('sk', { beer: 'pivo', 'Next {0} ready': 'Najbližšie: {0:t}', 'About {0}': 'O: {0}' })
    expect(tx('Next {0} ready', ['beer'])).toBe('Najbližšie: pivo')
    expect(tx('About {0}', ['beer'])).toBe('O: beer')
  })

  it('puts a space before a word where English goes on with a comma', () => {
    setLanguage('sk', { ', or import yours from': 'alebo importuj svoje z', ', and': ', a' })
    expect(tx(', or import yours from')).toBe(' alebo importuj svoje z')
    expect(tx(', and')).toBe(', a')
  })

  it('tells two meanings of a word apart', () => {
    expect(tx('Close##alike')).toBe('Close')
    setLanguage('sk', { Close: 'Zavrieť', 'Close##alike': 'Podobné' })
    expect([tx('Close'), tx('Close##alike')]).toEqual(['Zavrieť', 'Podobné'])
  })
})

describe('the choice', () => {
  it('leaves English dates as they were', () => {
    expect([uiLocale('en-GB'), uiLocale()]).toEqual(['en-GB', undefined])
    setLanguage('sk')
    expect([uiLocale('en-GB'), uiLocale()]).toEqual(['sk', 'sk'])
  })

  it('reads anything it does not know as English', () => {
    localStorage.setItem(LANGUAGE_KEY, '../x')
    expect(storedLanguage()).toBe('en')
  })

  const boot = (status: number, body: string) => {
    const asked: string[] = []
    vi.stubGlobal('XMLHttpRequest', class {
      status = status
      responseText = body
      open(_method: string, url: string) { asked.push(url) }
      send() {}
    })
    runInThisContext(LANGUAGE_BOOT_SCRIPT)
    return asked
  }

  it('loads the catalogue before the app, and nothing for English', () => {
    expect(boot(200, '{}')).toEqual([])
    localStorage.setItem(LANGUAGE_KEY, 'sk')
    expect(boot(200, '{"Save":"Uložiť"}')).toEqual(['/locales/sk.json'])
    expect(window.__hoppybrewLanguage).toEqual({ code: 'sk', words: { Save: 'Uložiť' } })
  })

  it('stays English when the file is missing or broken', () => {
    localStorage.setItem(LANGUAGE_KEY, 'sk')
    boot(404, 'no')
    boot(200, '<html>')
    expect(window.__hoppybrewLanguage).toBeUndefined()
  })
})

describe('a figure in a language with a decimal comma', () => {
  it('has the comma, alone and inside a text', () => {
    setLanguage('cs', { 'Target {0} vol': 'Cíl {0} obj.' })
    expect([1.048, '1.048', '5.2%', '≈ 2.4 obj.', '20.0 L', '-0.5 °C', '(5.2 %)', '3.5–4.5 kg', '1.052 → 1.010', '12.3 psi (0.85 bar)', 'pH 5.4'].map(shownFigure)).toEqual([
      '1,048', '1,048', '5,2%', '≈ 2,4 obj.', '20,0 L', '-0,5 °C', '(5,2 %)', '3,5–4,5 kg', '1,052 → 1,010', '12,3 psi (0,85 bar)', 'pH 5,4',
    ])
    expect(tx('Target {0} vol', [2.4])).toBe('Cíl 2,4 obj.')
    expect(tx('Target {0} vol', ['2.40'])).toBe('Cíl 2,40 obj.')
  })

  it('leaves names, versions, addresses and what is not a figure alone', () => {
    setLanguage('sk')
    const kept = ['Pale Ale 1.048', '8.6 Red', 'v2.17', '2.17.0', '192.168.1.20', '12.5.2026', '', null, undefined, 12, true]
    expect(kept.map(shownFigure)).toEqual(['Pale Ale 1.048', '8.6 Red', 'v2.17', '2.17.0', '192.168.1.20', '12.5.2026', '', null, undefined, '12', true])
  })

  it('has the word for packs and pieces, with an amount and alone (#457)', () => {
    setLanguage('sk', { 'pkg##unit': 'bal.', 'pcs##unit': 'ks', '{0} missing': 'chýba {0}' })
    expect(['2 pkg', '1.5 pkg', '1,5 pkg', '3 pcs', 'pkg', '0.5 kg + 2 pkg'].map(shownFigure)).toEqual([
      '2 bal.', '1,5 bal.', '1,5 bal.', '3 ks', 'bal.', '0,5 kg + 2 bal.',
    ])
    expect(tx('{0} missing', ['1.5 pkg'])).toBe('chýba 1,5 bal.')
    expect(shownFigure('Yeast 2 pkg')).toBe('Yeast 2 pkg')
  })

  it('changes nothing in English', () => {
    setLanguage('en')
    expect(shownFigure('2 pkg')).toBe('2 pkg')
    expect(shownFigure(1.048)).toBe(1.048)
    expect(tx('Target {0} vol', ['2.40'])).toBe('Target 2.40 vol')
  })
})
