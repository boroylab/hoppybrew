/** How the catalogue writes a pack's size and what a price is for (#416). */
import { describe, expect, it } from 'vitest'
import { amountText, packText, perText } from '@/lib/cataloguePrice'

describe('the size of a pack', () => {
  it('goes to kilograms and litres from a thousand', () => {
    expect(amountText(100, 'g')).toBe('100 g')
    expect(amountText(1500, 'g')).toBe('1.5 kg')
    expect(amountText(750, 'ml')).toBe('750 ml')
    expect(amountText(5000, 'ml')).toBe('5 l')
    expect(amountText(1, 'pcs')).toBe('1 piece')
    expect(amountText(100, 'pcs')).toBe('100 pieces')
  })

  it('is empty when no shop says it', () => {
    expect(packText({ g: 11.5 })).toBe('11.5 g')
    expect(packText({})).toBe('')
    expect(packText(null)).toBe('')
  })
})

describe('what a price is for', () => {
  it('is said the short way for one kilogram, litre or piece', () => {
    expect(perText({ amount: 1000, unit: 'g' })).toBe('per kg')
    expect(perText({ amount: 1000, unit: 'ml' })).toBe('per litre')
    expect(perText({ amount: 1, unit: 'pcs' })).toBe('each')
  })

  it('else names the amount, and nothing for the pack itself', () => {
    expect(perText({ amount: 100, unit: 'g' })).toBe('per 100 g')
    expect(perText({ amount: 100, unit: 'pcs' })).toBe('per 100 pieces')
    expect(perText(null)).toBe('')
  })
})
