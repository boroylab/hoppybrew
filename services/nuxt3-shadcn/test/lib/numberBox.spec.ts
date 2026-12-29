import { describe, expect, it } from 'vitest'
import { gravityOf, isFilled, numberOf, numberText, stepped } from '@/lib/numberBox'

describe('what a number box understands (#257)', () => {
  it.each([
    ['5,4', 5.4], ['5.4', 5.4], ['1,012', 1.012], ['-0,5', -0.5], [',5', 0.5], ['5,', 5],
    ['12,5 g', 12.5], ['1 234,5', 1234.5], ['1.234,50', 1234.5], ['1,234.50', 1234.5], ['\u22122', -2],
  ])('reads %s as %s', (typed, number) => {
    expect(numberOf(numberText(typed)!)).toBe(number)
  })

  it.each(['abc', '1.2.3', '5a4', '--5', '1,234,567'])('refuses %s', (typed) => {
    expect(numberText(typed)).toBeNull()
  })

  it('takes the start of a number while it is typed, which is no figure yet', () => {
    for (const start of ['', '-', ',', '-.']) {
      expect(numberText(start)).toBe(start)
      expect(numberOf(start)).toBeNull()
    }
  })

  it('knows 0 from an empty box (#279)', () => {
    expect([0, '0', 5].map(isFilled)).toEqual([true, true, true])
    expect(['', '  ', null, undefined].map(isFilled)).toEqual([false, false, false, false])
  })

  it('steps without the noise of floating point, within its limits', () => {
    expect(stepped(0.2, 0.1, 1)).toBe(0.3)
    expect(stepped(1.05, 0.001, -1)).toBe(1.049)
    expect(stepped(null, 1, 1)).toBe(1)
    expect(stepped(0, 1, -1, 0)).toBe(0)
    expect(stepped(100, 1, 1, 0, 100)).toBe(100)
  })

  it('puts the point in a gravity written without it, and guesses at nothing else (#252)', () => {
    expect([1050, 998, 1012.5].map(gravityOf)).toEqual([1.05, 0.998, 1.0125])
    expect([1.05, 50, 12.5, 0, 1500].map(gravityOf)).toEqual([1.05, 50, 12.5, 0, 1500])
  })
})
