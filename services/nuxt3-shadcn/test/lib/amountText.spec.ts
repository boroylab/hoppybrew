import { afterEach, describe, expect, it } from 'vitest'
import slovak from '@/public/locales/sk.json'
import { amountText, savedAmountText, shownAmount, weighedText } from '@/lib/amountText'
import { formatGravity, formatLitres } from '@/composables/brewVolumes'
import { setLanguage } from '@/lib/translate'

describe('an amount as a brewer weighs it (#231)', () => {
  it('keeps a tenth of a gram of hops and 10 g of malt, a half going up', () => {
    expect(shownAmount('hops', 1.75)).toBe(1.8)
    expect(shownAmount('hops', 56.25)).toBe(56.3)
    expect(shownAmount('fermentables', 5.625)).toBe(5.63)
    expect(shownAmount('fermentables', 1.005)).toBe(1.01)
  })

  it('never shows a small amount as nothing', () => {
    expect(shownAmount('hops', 0.02)).toBe(0.02)
    expect(shownAmount('hops', 0)).toBe(0)
  })

  it('says it with its unit, and nothing for an amount that is not known', () => {
    expect(weighedText('hops', 1.75)).toBe('1.8 g')
    expect(weighedText('fermentables', '4.5')).toBe('4.5 kg')
    expect(weighedText('hops', null)).toBe('')
  })
})

describe('an amount in Slovak', () => {
  afterEach(() => setLanguage('en'))

  it('has a decimal comma and the Slovak word for a piece', () => {
    const shown = () => [weighedText('hops', 1.75), amountText(6.5, 'ml'), amountText(1, 'item'), amountText('2', 'items'), formatLitres(18.4)]
    expect(shown()).toEqual(['1.8 g', '6.5 ml', '1 item', '2 items', '18.4 L'])
    setLanguage('sk', slovak)
    expect(shown()).toEqual(['1,8 g', '6,5 ml', '1 ks', '2 ks', '18,4 L'])
    expect(formatGravity(1.05)).toMatch(/^1,050/)
    expect(amountText(null, 'item')).toBe('')
  })

  it('is saved as it always was, for the server to read back', () => {
    setLanguage('sk', slovak)
    expect(savedAmountText(6.5, 'ml')).toBe('6.5 ml')
    expect(savedAmountText(2, 'item')).toBe('2 items')
  })
})
