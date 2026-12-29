/**
 * The mash and sparge water of the plan on brew day (#280): the litres of the
 * planning page's Water card. The brew day did not show them at all.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BrewDayWaterPlan from '@/components/batch/brewday/BrewDayWaterPlan.vue'
import { brewDayWater } from '@/composables/brewDayWater'

const POT = { evap_rate: 10, trub_chiller_loss: 1 }
const batch = (more: Record<string, unknown> = {}) => ({
  id: 1,
  batch_size: 20,
  equipment_id: 3,
  recipe: { boil_time: 60 },
  inventory_fermentables: [
    { id: 1, name: 'Pale Ale', amount: 4, mashed: true },
    { id: 2, name: 'Sugar', amount: 1, mashed: false },
  ],
  ...more,
})
const said = (...args: Parameters<typeof brewDayWater>) =>
  mount(BrewDayWaterPlan, { props: { water: brewDayWater(...args) }, global: { stubs: { Icon: true } } })
    .findAll('span, p + p').map((part) => part.text().replace(/\s+/g, ' ')).join(' ')

describe('the water on brew day', () => {
  it('is worked out as in planning', () => {
    // 21 L / 0.9 + 4 L in the grain = 27.3 L, of which 4 kg x 2.5 L/kg to mash.
    expect(said(batch(), POT)).toBe('Mash water: 10 L Sparge water: 17.3 L As worked out in planning.')
  })

  it('is what the brewer typed there', () => {
    const plan = { mash_water_l: 14, batch_size_l: 20 }
    expect(said(batch({ water_plan: plan }), POT)).toBe(
      'Mash water: 14 L Sparge water: 13.3 L With the litres you typed in planning.'
    )
    expect(said(batch({ water_plan: plan, batch_size: 40 }), POT)).toContain('You typed the litres for 20 L')
  })

  it('names the litres left behind in the mash tun (#310), unless the brewer typed the total', () => {
    const pot = { ...POT, mash_tun_loss: 2.5 }
    expect(said(batch(), pot)).toBe(
      'Mash water: 10 L Sparge water: 19.8 L As worked out in planning. 2.5 L of it stays behind in the mash tun.'
    )
    // The dead space an import noted is not one of them.
    const noted = { ...POT, lauter_deadspace: 10 }
    expect(said(batch(), noted)).toBe(said(batch(), POT))
    expect(said(batch({ water_plan: { mash_water_l: 14 } }), pot)).toContain('2.5 L of it')
    expect(said(batch({ water_plan: { total_water_l: 30 } }), pot)).not.toContain('stays behind')
    expect(said(batch({ inventory_fermentables: [] }), pot)).not.toContain('stays behind')
  })

  it('leaves out what it cannot know', () => {
    // The equipment is not loaded: its losses are not known.
    expect(said(batch(), null)).toContain('Mash water: 10 L Sparge water: —')
    const noSize = said(batch({ batch_size: 0 }), POT)
    expect(noSize).toContain('Mash water: 10 L Sparge water: —')
    expect(noSize).toContain('This batch has no size')
  })

  it('says that it counts an hour of boil when the recipe has none, and takes 0 as no boil', () => {
    const none = said(batch({ recipe: { boil_time: null } }), POT)
    expect(none).toContain('Sparge water: 17.3 L')
    expect(none).toContain('The recipe has no boil time, so 60 min is counted.')
    // 21 L + 4 L in the grain, and nothing boils off.
    expect(said(batch({ recipe: { boil_time: 0 } }), POT)).toBe(
      'Mash water: 10 L Sparge water: 15 L As worked out in planning.'
    )
  })

  it('is one figure when nothing is mashed', () => {
    expect(said(batch({ inventory_fermentables: [] }), POT)).toContain('Water: 23.3 L')
  })
})
