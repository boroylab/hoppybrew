import { describe, expect, it } from 'vitest'
import { changedElsewhere, changesFrom, flatten, nest, onlyChanged, sameValue } from '@/lib/changes'

describe('sameValue', () => {
  it('takes null, an empty text, an unticked box and an empty list for nothing', () => {
    for (const nothing of [undefined, '', false, []]) expect(sameValue(null, nothing)).toBe(true)
  })

  it('keeps 0 apart from nothing', () => {
    expect(sameValue(0, null)).toBe(false)
    expect(sameValue(0, false)).toBe(false)
    expect(sameValue({ a: 1, b: { c: 2, d: 3 } }, { b: { d: 3, c: 2 }, a: 1 })).toBe(true)
    expect(sameValue([1, 2], [2, 1])).toBe(false)
  })
})

describe('changesFrom', () => {
  it('sends only what was changed, with what was there before', () => {
    const loaded = { og: 1.05, fg: null, name: 'Batch' }
    expect(changesFrom(loaded, { og: 1.05, fg: 1.01, name: 'Batch' })).toEqual({ fg: 1.01, base: { fg: null } })
  })

  it('is null when nothing was changed', () => {
    expect(changesFrom({ note: null }, { note: '' })).toBeNull()
  })

  it('compares a list by what is in it', () => {
    const kegs = [{ size_l: 19 }]
    expect(changesFrom({ kegs }, { kegs: [{ size_l: 19 }] })).toBeNull()
    expect(changesFrom({ kegs }, { kegs: [{ size_l: 9 }] })?.base).toEqual({ kegs })
  })
})

it('onlyChanged is what a form changed, an emptied box included', () => {
  const opened = { name: 'Malt', notes: 'old', point: 0, unit: null }
  expect(onlyChanged(opened, { name: 'Malt', notes: null, point: 5, unit: '' })).toEqual({ notes: null, point: 5 })
  expect(onlyChanged(opened, { ...opened })).toEqual({})
})

it('changedElsewhere names the fields the answer has another value for', () => {
  const sent = { og: 1.052, fg: 1.01, base: { og: 1.05, fg: null } }
  expect(changedElsewhere(sent, { og: 1.048, fg: 1.01, name: 'x' })).toEqual(['og'])
})

it('flatten and nest are each other the other way round', () => {
  const state = { mashPh: 5.4, init: { heatWater: true }, mashActuals: { 7: { ramp: 12, temp: null } } }
  expect(flatten(state)).toEqual({
    mashPh: 5.4,
    'init/heatWater': true,
    'mashActuals/7/ramp': 12,
    'mashActuals/7/temp': null,
  })
  expect(nest(flatten(state))).toEqual(state)
})
