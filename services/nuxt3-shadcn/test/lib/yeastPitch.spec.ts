/** What kind of yeast it is, for the rate it is pitched at (#261). */
import { describe, expect, it } from 'vitest'
import { DRY_SACHET_G, isDryYeast, isLagerYeast, mainYeast } from '@/lib/yeastPitch'
import { contractCase } from '../utils/calculatorContract'

describe('the kind of yeast', () => {
  it.each([
    [{ type: 'Lager' }, true],
    [{ type: 'Ale', name: 'A dry yeast' }, false],
    // A new yeast is an ale until somebody changes it.
    [{ type: 'Ale', name: 'SafLager W-34/70' }, true],
    [{ max_temperature: 18 }, true],
    [{ max_temperature: 20 }, false],
    [{ max_temperature: null }, false],
    [null, false],
  ])('%o is a lager: %s', (yeast, lager) => {
    expect(isLagerYeast(yeast)).toBe(lager)
  })

  it('is dry by its form, or because it is weighed', () => {
    expect([{ form: 'Dry' }, { form: 'Liquid', amount_is_weight: true }, { amount_is_weight: true }, {}].map(isDryYeast)).toEqual([true, false, true, false])
  })

  it('is the one that ferments the beer, not the one for the secondary', () => {
    const [brett, ale] = [{ name: 'Brett', add_to_secondary: true }, { name: 'Ale' }]
    expect(mainYeast([brett, ale])).toBe(ale)
    expect(mainYeast([brett])).toBe(brett)
    expect(mainYeast([])).toBeNull()
  })
})

it('a sachet is as big here as on the server', () => {
  expect(contractCase('yeast-dry-ale').response.package_g).toBe(DRY_SACHET_G)
})
