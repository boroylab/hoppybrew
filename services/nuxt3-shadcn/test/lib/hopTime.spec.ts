/** A dry hop's time is days, also where a row still holds minutes (#222, #223). */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { dryHopText, hopTime, minutesText } from '@/lib/hopTime'
import { batchDryHopOffset } from '@/composables/batchSchedule'
import { ingredientFormFrom } from '@/composables/recipeIngredientEditor'
import { changeText, type IngredientSide } from '@/lib/brewAgain'
import BrewDayBrewBill from '@/components/batch/brewday/BrewDayBrewBill.vue'
import HopsBlock from '@/components/recipe/HopsBlock.vue'
import HopsCard from '@/components/batch/planning/HopsCard.vue'

const dry = (time: number | null, display_time?: string) => ({ use: 'Dry Hop', time, display_time })

describe('minutesText', () => {
  it('says days for what is in for days', () => {
    expect(minutesText(15)).toBe('15 min')
    expect(minutesText(10080)).toBe('7 days')
  })
})

describe('the time of a hop', () => {
  // The same cases as the server's test_dry_hop_time.py.
  it.each([
    [dry(5), 5],
    [dry(90), 90],
    [dry(365), 365],
    [dry(4320), 3],
    [dry(4320, '3.0 Days'), 3],
    [dry(3, '3 days'), 3],
    [dry(720), 0.5],
    [dry(0.5, '12 hours'), 0.5],
    [dry(120, '2 hours'), 2 / 24],
    [dry(null), undefined],
    [{ use: 'Boil', time: 4320 }, 4320],
  ])('%o is %d', (hop, time) => {
    expect(hopTime(hop)).toBe(time)
  })

  it('is said in days, or in hours when it is less than one', () => {
    expect(dryHopText(dry(1))).toBe('1 day')
    expect(dryHopText(dry(3.5))).toBe('3.5 days')
    expect(dryHopText(dry(4320))).toBe('3 days')
    expect(dryHopText(dry(0.5))).toBe('12 hours')
    expect(dryHopText(dry(null))).toBe('')
  })
})

describe('days, wherever a dry hop is shown', () => {
  const HOPS = [
    { id: 1, name: 'Citra', use: 'Dry Hop', time: 5, amount: 50 },
    { id: 2, name: 'Mosaic', use: 'dry hop', time: 4320, amount: 50 },
    { id: 3, name: 'Magnum', use: 'Boil', time: 60, amount: 20 },
    { id: 4, name: 'Cascade', use: 'Boil', time: 0, amount: 20 },
  ]
  const global = { stubs: { Icon: true, IngredientLinkDialog: true, Badge: true, Button: true, NuxtLink: true, RecipeIngredientRowActions: true } }

  it('on the recipe page, after the hops of the boil', () => {
    const text = mount(HopsBlock, { props: { hops: HOPS }, global }).text()
    expect(text).toContain('5 days')
    expect(text).toContain('3 days')
    expect(text).toContain('60 min')
    expect(text).not.toMatch(/\b(5|4320) min/)
    const order = ['Magnum', 'Cascade', 'Citra', 'Mosaic'].map((name) => text.indexOf(name))
    expect(order).toEqual([...order].sort((a, b) => a - b))
  })

  it('on brew day', () => {
    const text = mount(BrewDayBrewBill, {
      props: { hops: HOPS, fermentables: [], miscs: [], yeasts: [] },
      global,
    }).text()
    expect(text).toContain('Dry Hop 5 days')
    expect(text).toContain('dry hop 3 days')
    expect(text).toContain('Boil 60m')
  })

  it('says no time on the brew bill for a boil hop without one', () => {
    const text = mount(BrewDayBrewBill, {
      props: { hops: [{ ...HOPS[0], use: 'Boil', time: null, display_time: null }], fermentables: [], miscs: [], yeasts: [] },
      global,
    }).text()
    expect(text).toMatch(/· Boil\s+\d/)
    expect(text).not.toMatch(/Boil\s+m/)
  })

  it('on the planning page', () => {
    const rows = HOPS.map((hop) => ({ ...hop, stockAmount: 0, orderAmount: 0, onOrder: false }))
    const text = mount(HopsCard, { props: { rows: rows as never, weight: 1, ibu: 1, onOrderCount: 0 }, global }).text()
    expect(text).toContain('5 days')
    expect(text).toContain('3 days')
    expect(text).toContain('60 min')
  })

  it('shows a dash on the planning page for a boil hop without a time', () => {
    const rows = [{ ...HOPS[0], use: 'Boil', time: null, display_time: null, stockAmount: 0, orderAmount: 0, onOrder: false }]
    const text = mount(HopsCard, { props: { rows: rows as never, weight: 1, ibu: null as never, onOrderCount: 0 }, global }).text()
    expect(text).not.toMatch(/\bmin\b/)
  })

  it('in the box of the recipe editor, which asks for days', () => {
    expect(ingredientFormFrom('hop', dry(4320), 'ebc').time).toBe('3')
    expect(ingredientFormFrom('hop', { use: 'Boil', time: 60 }, 'ebc').time).toBe('60')
  })

  it('in what Brew again says was changed', () => {
    const side = (time: number): IngredientSide => ({
      amount: 60, unit: 'g', display: null, use: 'Dry Hop', time, alpha: null,
    })
    expect(changeText({ kind: 'hop', name: 'Citra', planned: side(3), brewed: side(5) })).toEqual({
      before: '3 days', after: '5 days',
    })
  })

  it('and in the plan, where a long one goes in earlier', () => {
    expect(batchDryHopOffset([dry(4320)])).toBe(11)
  })
})
