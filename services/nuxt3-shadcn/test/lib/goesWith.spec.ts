/** Why a product goes with another, which the server writes in English (#416). */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { GOES_WITH_REASONS, goesWithReason } from '@/lib/goesWith'
import { setLanguage } from '@/lib/translate'

const modules = resolve(__dirname, '../../../backend/modules')
const locale = (code: string) => JSON.parse(readFileSync(resolve(__dirname, `../../public/locales/${code}.json`), 'utf8'))

describe('the reasons of "Goes with it"', () => {
  afterEach(() => setLanguage('en'))

  it('are the ones the server gives', () => {
    const map = readFileSync(`${modules}/product_goes_with.py`, 'utf8')
    const theirs = new Set([...map.matchAll(/Complement\("[^"]+", "([^"]+)"/g)].map((found) => found[1]!))
    expect(theirs.size).toBeGreaterThan(80)
    const service = readFileSync(`${modules}/product_goes_with_service.py`, 'utf8')
    expect(service).toContain('"Bought together before"')
    expect(service).toContain(' · bought together before"')
    expect(map).toContain(' · fits {')
    expect([...theirs, 'Bought together before'].sort()).toEqual([...GOES_WITH_REASONS].sort())
  })

  it('are in the chosen language, with what the two have in common', () => {
    const said = 'Taps the keg · fits Ball lock, 9.5 mm line · bought together before'
    expect(goesWithReason(said)).toBe(said)
    setLanguage('sk', locale('sk'))
    expect(goesWithReason(said)).toBe('Narazí sud · pasuje na Ball lock, 9,5 mm line · už kúpené spolu')
    expect(goesWithReason('Bought together before')).toBe('Už kúpené spolu')
    expect(goesWithReason('Something new')).toBe('Something new')
    for (const code of ['sk', 'cs']) {
      setLanguage(code as 'sk' | 'cs', locale(code))
      expect(GOES_WITH_REASONS.filter((reason) => goesWithReason(reason) === reason), code).toEqual([])
    }
  })
})
