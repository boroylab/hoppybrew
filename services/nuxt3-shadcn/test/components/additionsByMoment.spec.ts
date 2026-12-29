/**
 * Hops and miscs are listed when they go in (#233, #246).
 *
 * A mash hop was on the list of the boil, at minutes of the boil; a first wort
 * hop was there as a 60-minute one and missing in planning; and a boil hop
 * without a time was nowhere at all, without a word.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, reactive, ref } from 'vue'

import BoilScheduleCard from '@/components/batch/BoilScheduleCard.vue'
import BrewDayBoilPhase from '@/components/batch/brewday/BrewDayBoilPhase.vue'
import BrewDayBrewBill from '@/components/batch/brewday/BrewDayBrewBill.vue'
import BrewDayMashHops from '@/components/batch/brewday/BrewDayMashHops.vue'
import { additionMoment, brewDayBoilAdditions, brewDayMashAdditions, groupBoilAdditions, restoreBrewDayState } from '@/composables/brewDay'
import { emptyIngredientForm, ingredientFormError } from '@/composables/recipeIngredientEditor'
import { useBatchIngredientRows } from '@/composables/useBatchIngredientRows'
import { useBrewDayAlarms } from '@/composables/useBrewDayAlarms'
import { useBrewDayBoil } from '@/composables/useBrewDayBoil'
import { specGlobals } from '../utils/specGlobals'

const HOPS = [
  { id: 1, name: 'Magnum', amount: 20, use: 'Boil', time: 60 },
  { id: 2, name: 'Saaz', amount: 25, use: 'First Wort', time: 60 },
  { id: 3, name: 'Fuggle', amount: 30, use: 'Mash', time: 60 },
  { id: 4, name: 'Cascade', amount: 15, use: 'Boil', time: null },
  { id: 5, name: 'Citra', amount: 40, use: 'Whirlpool', time: null },
  { id: 6, name: 'Mosaic', amount: 50, use: 'Dry Hop', time: null },
  { id: 7, name: 'Amarillo', amount: 10, use: 'Boil', time: 0 },
]
const MISCS = [
  { id: 1, name: 'Irish Moss', amount: 5, unit: 'g', use: 'Boil', time: 10 },
  { id: 2, name: 'Coriander', amount: 12, unit: 'g', use: 'Boil', time: null },
  { id: 3, name: 'Gypsum', amount: 4, unit: 'g', use: 'Mash', time: null },
]
const stubs = { global: { stubs: { Icon: true, Checkbox: true } } }

describe('the additions of the boil on brew day', () => {
  const additions = brewDayBoilAdditions(HOPS, MISCS)

  it('begin with what has no time, then the first wort, then by time', () => {
    expect(additions.map((a) => [a.name, a.time, a.firstWort ?? false])).toEqual([
      ['Cascade', null, false],
      ['Coriander', null, false],
      ['Saaz', null, true],
      ['Magnum', 60, false],
      ['Irish Moss', 10, false],
      ['Amarillo', 0, false],
    ])
  })

  it('are on the timeline only with a time', () => {
    expect(groupBoilAdditions(additions).map((g) => g.time)).toEqual([60, 10, 0])
  })

  it('know the other words for first wort and mash', () => {
    const hop = (use: string) => [{ id: 9, name: 'Hop', amount: 1, use, time: 60 }]
    expect(brewDayBoilAdditions(hop('FWH'), [])[0].firstWort).toBe(true)
    expect(brewDayBoilAdditions(hop('mash'), [])).toEqual([])
    expect(brewDayMashAdditions(hop('Mash Hop'), []).map((a) => a.key)).toEqual(['hop-9'])
  })

  it('say on the card when they go in', () => {
    const state = reactive(restoreBrewDayState({}))
    const boil = reactive(
      useBrewDayBoil(() => ({ recipe: { boil_time: 60 } }), state, ref(HOPS), ref(MISCS), {
        boilElapsedSec: ref(null),
        boilElapsedMin: ref(null),
      })
    )
    const card = mount(BrewDayBoilPhase, {
      props: {
        batch: {}, state, boil, boilElapsed: null, soundIsOff: false, whirlpoolElapsed: null, whirlpoolDone: false,
      },
      global: {
        stubs: { Icon: true, Checkbox: true, BrewDayVolumePrompt: true, BrewDayWhirlpool: true, BrewDayBoilTimeline: true },
      },
    })
    const lines = card.findAll('label').map((line) => line.text().replace(/\s+/g, ' '))
    expect(lines[0]).toContain('Cascade')
    expect(lines[0]).toContain('no time given')
    expect(lines[2]).toContain('Saaz')
    expect(lines[2]).toContain('before the boil')
    expect(lines[3]).toContain('@ 60 min')
    expect(card.text()).not.toContain('Fuggle')
  })
})

describe('the alarms of the boil', () => {
  it('ring for the additions with a time only', async () => {
    const toasts: string[] = []
    specGlobals.useNuxtApp = vi.fn(() => ({
      $toast: { info: (_m: string, o?: { title?: string }) => toasts.push(o?.title ?? '') },
    }))
    specGlobals.fetch = vi.fn(async () => ({ ok: true, status: 200, statusText: '', json: async () => ({}) }))
    const now = ref(Date.now())
    const state = reactive(restoreBrewDayState({ boilStartedAt: new Date(now.value).toISOString() }))
    const elapsed = ref(0)
    const host = mount(
      defineComponent({
        setup() {
          const boil = useBrewDayBoil(() => ({ recipe: { boil_time: 60 } }), state, ref(HOPS), ref(MISCS), {
            boilElapsedSec: elapsed,
            boilElapsedMin: ref(0),
          })
          useBrewDayAlarms(() => ({ id: 3 }), state, {
            now, mashElapsedMin: ref(null), plannedMashEndMin: ref(60), spargeHeatAtMin: ref(null),
            boilElapsedSec: elapsed, boilTime: boil.boilTime, boilAdditions: boil.boilAdditions,
            additionDue: boil.additionDue,
          })
          return () => h('div')
        },
      })
    )
    elapsed.value = 59 * 60
    now.value += 59 * 60_000
    await nextTick()
    expect(toasts).toEqual(['Add Magnum', 'Add Irish Moss'])
    host.unmount()
  })
})

describe('sugar and extract (#403)', () => {
  const BILL = [
    { id: 1, name: 'Pale malt', amount: 5, type: 'Grain', mashed: true },
    { id: 2, name: 'Table sugar', amount: 0.5, type: 'Sugar', mashed: false },
    { id: 3, name: 'Honey', amount: 0.3, type: 'Sugar', mashed: false, add_after_boil: true },
  ]

  it('is on the list of the boil, with its amount', () => {
    const additions = brewDayBoilAdditions(HOPS, MISCS, BILL)
    expect(additions.filter((a) => a.key.startsWith('fermentable')).map((a) => [a.name, a.amount, additionMoment(a)])).toEqual([
      ['Table sugar', '0.5 kg', 'usually in the boil'],
      ['Honey', '0.3 kg', 'after the boil'],
    ])
    expect(additions.at(-1)?.name).toBe('Honey')
    // Saaz goes in before the boil, so before the sugar that goes in during it.
    expect(additions.map((a) => a.name)).toEqual([
      'Cascade', 'Coriander', 'Saaz', 'Table sugar', 'Magnum', 'Irish Moss', 'Amarillo', 'Honey',
    ])
    expect(groupBoilAdditions(additions).map((g) => g.time)).toEqual([60, 10, 0])
  })

  it('stands apart from what is ground', () => {
    const bill = mount(BrewDayBrewBill, { props: { fermentables: BILL, hops: [], miscs: [], yeasts: [] }, ...stubs })
    const apart = bill.get('[data-testid="not-milled"]').text()
    expect(apart).toContain('Table sugar')
    expect(apart).not.toContain('Pale malt')
    const grainOnly = mount(BrewDayBrewBill, { props: { fermentables: BILL.slice(0, 1), hops: [], miscs: [], yeasts: [] }, ...stubs })
    expect(grainOnly.find('[data-testid="not-milled"]').exists()).toBe(false)
  })
})

describe('the hops and salts of the mash', () => {
  it('are listed with the mash and ticked there', async () => {
    const state = reactive(restoreBrewDayState({}))
    const card = mount(BrewDayMashHops, { props: { state, additions: brewDayMashAdditions(HOPS, MISCS) }, ...stubs })
    expect(card.text()).toContain('Fuggle')
    expect(card.text()).toContain('30 g')
    expect(card.text()).toMatch(/Gypsum.*4 g/)
    expect(card.text()).not.toContain('Magnum')
    card.findComponent({ name: 'Checkbox' }).vm.$emit('update:checked', true)
    expect(state.boilAdditionsDone).toEqual({ 'hop-3': true })
  })

  it('says so when nobody gave an amount', () => {
    const hops = [{ id: 9, name: 'Fuggle', amount: null, use: 'Mash' }]
    const state = reactive(restoreBrewDayState({}))
    expect(mount(BrewDayMashHops, { props: { state, additions: brewDayMashAdditions(hops, []) }, ...stubs }).text()).toContain('no amount')
    const bill = mount(BrewDayBrewBill, { props: { fermentables: [], hops, miscs: [], yeasts: [] }, ...stubs })
    expect(bill.text()).toContain('no amount')
  })

  it('take no room when there are none', () => {
    const state = reactive(restoreBrewDayState({}))
    expect(mount(BrewDayMashHops, { props: { state, additions: [] }, ...stubs }).text()).toBe('')
  })
})

describe('the boil schedule on planning', () => {
  const rows = () => {
    const made = useBatchIngredientRows(
      ref({ id: 7, batch_size: 20, inventory_hops: HOPS, inventory_miscs: MISCS }),
      ref(1),
      { fetchBatchStock: vi.fn(async () => []), fetchWantedItems: vi.fn(async () => []) } as never,
      { save: vi.fn(async () => null), canEdit: () => true, toast: { error: vi.fn() } }
    )
    made.hydrateHopsFromBatch()
    made.hydrateMiscsFromBatch()
    return made
  }

  it('has the same additions as brew day', () => {
    const { boilScheduleBefore, boilScheduleGroups } = rows()
    expect(boilScheduleBefore.value.map((i) => [i.kind, i.tooltip, i.firstWort ?? false])).toEqual([
      ['hop', 'Cascade 15 g', false],
      ['misc', 'Coriander 12 g', false],
      ['hop', 'Saaz 25 g', true],
    ])
    expect(boilScheduleGroups.value.map((g) => [g.time, g.items.map((i) => i.tooltip)])).toEqual([
      [60, ['Magnum 20 g']],
      [10, ['Irish Moss 5 g']],
      [0, ['Amarillo 10 g']],
    ])
  })

  it('writes out what is not on the line', () => {
    const { boilScheduleBefore, boilScheduleGroups } = rows()
    const text = mount(BoilScheduleCard, {
      props: { boilTime: 60, groups: boilScheduleGroups.value, before: boilScheduleBefore.value },
      ...stubs,
    }).text().replace(/\s+/g, ' ')
    expect(text).toMatch(/Cascade 15 g.*no time given.*Saaz 25 g.*before the boil/)
  })
})

describe('the recipe form', () => {
  const hop = (over: Record<string, unknown>) => ({ ...emptyIngredientForm('hop'), name: 'Magnum', ...over })

  it('asks for the time of a boil hop', () => {
    expect(ingredientFormError(hop({ use: 'Boil', time: '' }), 'hop')).toMatch(/time/)
    expect(ingredientFormError(hop({ use: 'Boil', time: 60 }), 'hop')).toBe('')
    // At flame-out is a time.
    expect(ingredientFormError(hop({ use: 'Boil', time: 0 }), 'hop')).toBe('')
    expect(ingredientFormError(hop({ use: 'Boil', time: '0' }), 'hop')).toBe('')
  })

  it('does not ask for it where it is not needed', () => {
    for (const use of ['First Wort', 'Whirlpool', 'Dry Hop', 'Mash', '']) {
      expect(ingredientFormError(hop({ use, time: '' }), 'hop')).toBe('')
    }
    expect(ingredientFormError({ ...emptyIngredientForm('misc'), name: 'Moss', use: 'Boil' }, 'misc')).toBe('')
  })
})
