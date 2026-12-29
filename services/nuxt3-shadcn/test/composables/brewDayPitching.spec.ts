/** When the wort is cold enough to pitch (#260): the yeast, the plan, a general figure. */
import { describe, expect, it } from 'vitest'
import { pitchingRange, pitchingState } from '@/composables/brewDayPitching'

const LAGER = { type: 'Lager', min_temperature: 9, max_temperature: 15 }
const ALE = { type: 'Ale', min_temperature: 18, max_temperature: 26 }

describe('pitchingRange', () => {
  it("is the yeast's own range, whatever the plan says", () => {
    expect(pitchingRange([LAGER], 20)).toMatchObject({ min: 9, max: 15, source: 'yeast' })
  })

  it('is where two yeasts both work, or the first one where they never do', () => {
    expect(pitchingRange([ALE, { min_temperature: 15, max_temperature: 22 }], null)).toMatchObject({
      min: 18, max: 22,
    })
    expect(pitchingRange([ALE, LAGER], null)).toMatchObject({ min: 18, max: 26 })
  })

  it("is the plan's first step for a yeast that does not say", () => {
    expect(pitchingRange([{ type: 'Lager' }], 10)).toMatchObject({ min: 8, max: 12, source: 'plan' })
    expect(pitchingRange([], 19)).toMatchObject({ min: 17, max: 21, source: 'plan' })
  })

  it('is a general figure with neither, by the kind of yeast', () => {
    expect(pitchingRange([], null)).toEqual({ min: 18, max: 22, source: 'general', kind: 'ale' })
    expect(pitchingRange([{ type: 'Lager' }], null)).toEqual({
      min: 8, max: 14, source: 'general', kind: 'lager',
    })
  })

  it('is not below the lowest figure of a yeast that has no highest', () => {
    const yeast = [{ type: 'Ale', min_temperature: 20 }]
    expect(pitchingRange(yeast, null)).toEqual({ min: 20, max: 24, source: 'general', kind: 'ale' })
    expect(pitchingState(19, pitchingRange(yeast, null))).toBe('cold')
    // How warm it may be is not known, so it is never "ready".
    expect(pitchingState(21, pitchingRange(yeast, null))).toBe('likely')
    expect(pitchingRange(yeast, 19)).toMatchObject({ min: 20, max: 21, source: 'plan' })
    expect(pitchingRange(yeast, 10)).toMatchObject({ min: 20, source: 'general' })
  })

  it('does not use a range that cannot be right', () => {
    for (const range of [[48, 59], [20, 15], [0, 0], [null, null], ['', '']]) {
      const [min_temperature, max_temperature] = range
      expect(pitchingRange([{ min_temperature, max_temperature }], null).source).toBe('general')
    }
    // Only a highest figure: still the yeast's own.
    expect(pitchingRange([{ max_temperature: 15 }], null)).toMatchObject({ min: 8, max: 15 })
  })
})

describe('pitchingState', () => {
  const lager = pitchingRange([LAGER], null)

  it.each([
    [25, 'warm'], [15.5, 'warm'], [15, 'ready'], [9, 'ready'], [8.5, 'cold'], [0, 'cold'],
    [-5, 'check'], [250, 'check'], [100, 'warm'],
  ])('a lager yeast for 9 to 15 °C at %s is %s', (temperature, state) => {
    expect(pitchingState(temperature, lager)).toBe(state)
  })

  it('says nothing without a temperature', () => {
    expect(pitchingState(null, lager)).toBeNull()
  })

  it('never says ready on a general figure', () => {
    expect(pitchingState(20, pitchingRange([], null))).toBe('likely')
  })
})
