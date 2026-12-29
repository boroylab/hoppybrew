/**
 * The batch planner plans its water from the losses brews measured (#457).
 *
 * Every live equipment profile has `evap_rate` 0 (what the Brewfather import
 * left), and the planner read that 0 as "use 10 %/h" and a missing trub loss
 * as "use 2 L", with nothing on the card to say so. The rules pinned here:
 *
 * - each loss figure comes from the pot's measured brews first, then from a
 *   typed profile value above 0, then from a default -- and says which;
 * - evaporation is a share of the **pre-boil** volume per hour, the same base
 *   `services/backend/modules/brew_losses.py` measures it on, so the figures
 *   one brew measured plan that brew's own volumes back.
 */

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { defineComponent, nextTick, ref } from 'vue'

import {
  lossSourceLabel,
  planningLosses,
  PLANNING_DEFAULTS,
} from '@/composables/useBatchEquipmentSelection'
import {
  fermenterVolumeFromWater,
  plannedLosses,
  plannedWater,
  planWaterVolumes,
  useBatchWaterVolumes,
  type WaterVolumesEquipment,
} from '@/composables/useBatchWaterVolumes'

const NOTHING_MEASURED = {
  evaporation_pct_per_h: { mean: null as number | null, brews: 0 },
  evaporation_l_per_h: { mean: null as number | null, brews: 0 },
  grain_absorption_l_per_kg: { mean: null as number | null, brews: 0 },
  trub_chiller_loss_l: { mean: null as number | null, brews: 0 },
  fermenter_loss_l: { mean: null as number | null, brews: 0 },
  mash_efficiency_pct: { mean: null as number | null, brews: 0 },
  brewhouse_efficiency_pct: { mean: null as number | null, brews: 0 },
}

/** A 70 L pot as typed, with nothing measured. */
const LIVE_POT = {
  evap_rate: 0,
  trub_chiller_loss: 1,
  brewhouse_efficiency: 75.8,
  measured_from_brews: NOTHING_MEASURED,
}

const MEASURED_POT = {
  evap_rate: 12,
  trub_chiller_loss: 3,
  brewhouse_efficiency: 75,
  measured_from_brews: {
    ...NOTHING_MEASURED,
    evaporation_pct_per_h: { mean: 8.5, brews: 3 },
    grain_absorption_l_per_kg: { mean: 0.797, brews: 1 },
    trub_chiller_loss_l: { mean: 2, brews: 2 },
    brewhouse_efficiency_pct: { mean: 71.2, brews: 2 },
  },
}

describe('each loss figure has one of three sources', () => {
  it('takes the measured mean first, over a typed value', () => {
    const losses = planningLosses(MEASURED_POT)

    expect(losses.evapRate).toEqual({ value: 8.5, source: 'measured', brews: 3 })
    expect(losses.trubLoss).toEqual({ value: 2, source: 'measured', brews: 2 })
    expect(losses.grainAbsorption).toEqual({ value: 0.797, source: 'measured', brews: 1 })
    expect(losses.brewhouseEfficiency).toEqual({ value: 71.2, source: 'measured', brews: 2 })
  })

  it('falls back to the typed profile value when no brew measured it', () => {
    const losses = planningLosses({ ...LIVE_POT, evap_rate: 9 })

    expect(losses.evapRate).toEqual({ value: 9, source: 'profile', brews: 0 })
    expect(losses.trubLoss).toEqual({ value: 1, source: 'profile', brews: 0 })
    expect(losses.brewhouseEfficiency).toEqual({ value: 75.8, source: 'profile', brews: 0 })
  })

  it('reads a typed 0 as not set, and uses the labelled default', () => {
    // Exactly live: evap_rate 0 on every profile.
    const losses = planningLosses(LIVE_POT)

    expect(losses.evapRate).toEqual({
      value: PLANNING_DEFAULTS.evapRate,
      source: 'default',
      brews: 0,
    })
    expect(planningLosses({ trub_chiller_loss: 0 }).trubLoss.source).toBe('default')
    expect(planningLosses({ evap_rate: null }).evapRate.source).toBe('default')
  })

  it('has no profile source for grain absorption: measured or default', () => {
    expect(planningLosses(LIVE_POT).grainAbsorption).toEqual({
      value: PLANNING_DEFAULTS.grainAbsorption,
      source: 'default',
      brews: 0,
    })
  })

  it('counts a measured 0 as a measurement', () => {
    const losses = planningLosses({
      trub_chiller_loss: 3,
      measured_from_brews: { trub_chiller_loss_l: { mean: 0, brews: 2 } },
    })

    expect(losses.trubLoss).toEqual({ value: 0, source: 'measured', brews: 2 })
  })

  it('works with no equipment, or a profile without measurements', () => {
    expect(planningLosses(null).evapRate.source).toBe('default')
    expect(planningLosses({ evap_rate: 7 }).evapRate.source).toBe('profile')
  })

  it('labels each source the way the card shows it', () => {
    expect(lossSourceLabel({ source: 'measured', brews: 1 })).toBe('measured over 1 brew')
    expect(lossSourceLabel({ source: 'measured', brews: 3 })).toBe('measured over 3 brews')
    expect(lossSourceLabel({ source: 'profile', brews: 0 })).toBe('from profile')
    expect(lossSourceLabel({ source: 'default', brews: 0 })).toBe('default')
  })
})

describe('the water left behind in the mash tun (#310)', () => {
  // The issue's batch: 22 L, 1.3 L trub, 10 %/h, 4.95 kg of malt.
  // 23.3 L / 0.9 = 25.9 L before the boil, + 4.95 L in the grain = 30.8 L.
  const POT = { evap_rate: 10, trub_chiller_loss: 1.3 }
  const plan = (equipment: Record<string, unknown>, grainKg = 4.95, typed = {}) =>
    plannedWater(
      { batchSizeL: 22, grainKg, boilMinutes: 60, ...plannedLosses(equipment, typed) },
      typed
    )

  it('is added to the water, in the sparge', () => {
    expect(plan(POT)).toEqual({ mashWater: 12.4, spargeWater: 18.4, totalWater: 30.8 })
    expect(plan({ ...POT, mash_tun_loss: 2.5 })).toEqual({ mashWater: 12.4, spargeWater: 20.9, totalWater: 33.3 })
    expect(plan({ ...POT, mash_tun_loss: 0 }).totalWater).toBe(30.8)
    expect(plan({ ...POT, mash_tun_loss: null }).totalWater).toBe(30.8)
  })

  it('is not the dead space an import noted: that water reaches the boil', () => {
    const allInOne = { ...POT, lauter_deadspace: 10 }
    expect(plan(allInOne)).toEqual(plan(POT))
    expect(plan({ ...allInOne, mash_tun_loss: 0 })).toEqual(plan(POT))
    expect(plan({ ...allInOne, mash_tun_loss: 2.5 }).totalWater).toBe(33.3)
    const noted = { ...LIVE_POT, lauter_deadspace: 10 }
    expect(harness(noted).api.lossSources.value.mashTunLoss).toBeUndefined()
  })

  it('is not counted twice once the brews measured the loss in the mash', () => {
    const measured_from_brews = { grain_absorption_l_per_kg: { mean: 1.5, brews: 2 } }
    const pot = { ...POT, mash_tun_loss: 2.5, measured_from_brews }
    expect(plan(pot)).toEqual(plan({ ...POT, measured_from_brews }))
    expect(planningLosses(pot)).toMatchObject({ mashTunLossL: 0, mashTunLossMeasured: true })
  })

  it('stays on top of an absorption typed for this batch, and out of a batch without a mash', () => {
    const pot = { ...POT, mash_tun_loss: 2.5 }
    // 25.9 + 4.95 x 0.8 + 2.5 = 32.3 L.
    expect(plan(pot, 4.95, { grain_absorption_l_per_kg: 0.8 }).totalWater).toBe(32.3)
    expect(plan(pot, 0)).toEqual(plan(POT, 0))
  })

  it('leaves the same beer in the fermenter, run forwards', () => {
    const losses = { grainKg: 4.95, boilMinutes: 60, ...plannedLosses({ ...POT, mash_tun_loss: 2.5 }) }
    expect(fermenterVolumeFromWater(33.34, losses)).toBeCloseTo(22, 1)
  })

  it('is named on the card, so the litres explain themselves', async () => {
    const { api, equip, grainKg } = harness({ ...LIVE_POT, mash_tun_loss: 2.5 })
    expect(api.waterValues.totalWater).toBe(73)
    expect(api.lossSources.value.mashTunLoss).toEqual({ litres: 2.5, measured: false })
    equip.value = { ...MEASURED_POT, mash_tun_loss: 2.5 }
    expect(api.lossSources.value.mashTunLoss).toEqual({ litres: 0, measured: true })
    equip.value = LIVE_POT
    expect(api.lossSources.value.mashTunLoss).toBeUndefined()
    equip.value = { ...LIVE_POT, mash_tun_loss: 2.5 }
    grainKg.value = 0
    expect(api.lossSources.value.mashTunLoss).toBeUndefined()
  })
})

describe('the worked example: one brew measured, planned back', () => {
  // One brew on a 50 L pot, 13.8 kg of grain, a 60 min boil:
  //
  //   water in 70 L -> pre-boil 59 L -> post-boil 54 L -> fermenter 52 L
  //
  // A worked example with whole numbers that are easy to follow.
  //
  // `brew_losses.py` turns that into (and `test_brew_losses.py` pins the same
  // numbers on the backend side):
  //
  //   mash loss  70 - 59 = 11 L, over 13.8 kg   = 0.797 L/kg   (3 decimals)
  //   boil       59 - 54 = 5 L, / 59 x 100 / 1 h = 8.5 %/h     (1 decimal)
  //   kettle     54 - 52                         = 2 L
  const MEASURED = { grainAbsorption: 0.797, evapRatePctPerHour: 8.5, trubLossL: 2 }
  const BREW = { waterIn: 70, preBoil: 59, postBoil: 54, fermenter: 52 }

  const plan = planWaterVolumes({
    batchSizeL: BREW.fermenter,
    grainKg: 13.8,
    boilMinutes: 60,
    mashThickness: 2.5,
    ...MEASURED,
  })

  it("gives back that brew's volumes, within the rounding of the figures", () => {
    expect(plan.postBoilVolume).toBeCloseTo(BREW.postBoil, 1)
    expect(Math.abs(plan.preBoilVolume - BREW.preBoil)).toBeLessThan(0.1)
    expect(Math.abs(plan.totalWater - BREW.waterIn)).toBeLessThan(0.1)
    expect(plan.mashWater).toBeCloseTo(34.5, 5)
    expect(plan.mashWater + plan.spargeWater).toBeCloseTo(plan.totalWater, 5)
  })

  it('and the same water, run forwards, lands in the fermenter', () => {
    const fermenter = fermenterVolumeFromWater(BREW.waterIn, {
      grainKg: 13.8,
      boilMinutes: 60,
      ...MEASURED,
    })

    expect(Math.abs(fermenter - BREW.fermenter)).toBeLessThan(0.1)
  })

  it('would not, on the old base (the rate times the batch size)', () => {
    // What the planner did before: evaporation = batch size x rate x hours.
    const oldPreBoil = BREW.fermenter + BREW.fermenter * 0.085 * 1 + MEASURED.trubLossL

    expect(BREW.preBoil - oldPreBoil).toBeGreaterThan(0.5)
  })
})

type Plan = Record<string, number> | null

function harness(
  equipment: WaterVolumesEquipment | null,
  { plan = null, size = 50 }: { plan?: Plan; size?: number | null } = {}
) {
  const equip = ref<WaterVolumesEquipment | null>(equipment)
  const batch = ref({ id: 1, water_plan: plan })
  const batchSize = ref(size)
  const grainKg = ref(13.8)
  const saves: unknown[] = []
  const away = ref(false)
  let api!: ReturnType<typeof useBatchWaterVolumes>
  mount(
    defineComponent({
      setup() {
        api = useBatchWaterVolumes({
          mashedGrainKg: () => grainKg.value,
          boilTime: ref(60),
          batchSize,
          equipment: equip,
          equipmentMissing: () => away.value,
          batch: () => batch.value,
          save: (typed) => saves.push(typed),
        })
        return () => null
      },
    })
  )
  return { equip, api, batch, batchSize, grainKg, saves, away }
}

describe('useBatchWaterVolumes: the planner uses and shows the sources', () => {
  it('gives no water from standard losses while the equipment is not loaded (#358)', async () => {
    const pot = { evap_rate: 18, trub_chiller_loss: 6 }
    const { api, equip, away, grainKg } = harness(null, { size: 20 })
    grainKg.value = 5
    away.value = true
    await nextTick()
    // The mash water comes from the grain alone: 5 kg x 2.5 L.
    expect(api.waterValues).toEqual({ mashWater: 12.5, spargeWater: null, totalWater: null })
    expect(api.waterLossParams).toEqual({ mashThickness: 2.5, grainAbsorption: null, evapRate: null, trubLoss: null })
    expect([api.lossSources.value, api.estimatedFinalVolume.value]).toEqual([{}, null])

    equip.value = pot
    away.value = false
    await nextTick()
    // (20 + 6) / 0.82 = 31.7 L before the boil, and 5 L in the grain.
    expect(api.waterValues).toEqual({ mashWater: 12.5, spargeWater: 24.2, totalWater: 36.7 })
  })

  it('plans a pot with a typed 0 from the default evaporation and the typed trub loss', async () => {
    const { api } = harness(LIVE_POT)
    await nextTick()

    expect(api.waterLossParams).toMatchObject({
      evapRate: 10,
      trubLoss: 1,
      grainAbsorption: 1,
    })
    expect(api.lossSources.value.evapRate.label).toBe('default')
    expect(api.lossSources.value.trubLoss.label).toBe('from profile')
    expect(api.lossSources.value.grainAbsorption.label).toBe('default')
    // 51 L post-boil / 0.9 = 56.67 L pre-boil, + 13.8 L absorbed = 70.5 L.
    expect(api.waterValues).toEqual({ mashWater: 34.5, spargeWater: 36, totalWater: 70.5 })
  })

  it('plans the worked example: measured absorption, default evaporation, typed trub', async () => {
    // Profile 2 as `GET /equipment-profiles` returns it once the brew's mash loss
    // (70 - 59 L over 13.8 kg) counts: no boil or kettle loss was measured,
    // evap_rate is a typed 0, trub_chiller_loss a typed 1 L.
    const { api } = harness({
      ...LIVE_POT,
      measured_from_brews: {
        ...NOTHING_MEASURED,
        grain_absorption_l_per_kg: { mean: 0.797, brews: 1 },
        brewhouse_efficiency_pct: { mean: 74.2, brews: 1 },
      },
    })
    await nextTick()

    expect(api.lossSources.value.grainAbsorption.label).toBe('measured over 1 brew')
    expect(api.lossSources.value.evapRate.label).toBe('default')
    expect(api.lossSources.value.trubLoss.label).toBe('from profile')
    // Before #457's planner change: 34.5 + 35.3 = 69.8 L (10 % of 50 L
    // evaporated, 1 L/kg absorbed).
    expect(api.waterValues).toEqual({ mashWater: 34.5, spargeWater: 33.2, totalWater: 67.7 })
  })

  it('plans from what the brews measured when there is a measurement', async () => {
    const { api } = harness(MEASURED_POT)
    await nextTick()

    expect(api.waterLossParams).toMatchObject({
      evapRate: 8.5,
      trubLoss: 2,
      grainAbsorption: 0.797,
    })
    expect(api.lossSources.value.evapRate.label).toBe('measured over 3 brews')
    expect(api.lossSources.value.trubLoss.label).toBe('measured over 2 brews')
    expect(api.lossSources.value.grainAbsorption.label).toBe('measured over 1 brew')
  })

  it('follows a change of equipment', async () => {
    const { api, equip } = harness(LIVE_POT)
    await nextTick()
    equip.value = MEASURED_POT
    await nextTick()

    expect(api.waterLossParams.evapRate).toBe(8.5)
    expect(api.lossSources.value.evapRate.source).toBe('measured')
  })

  it('says "edited here" once the brewer types over a figure', async () => {
    const { api } = harness(LIVE_POT)
    await nextTick()
    api.waterLossParams.evapRate = 7

    expect(api.lossSources.value.evapRate).toMatchObject({ source: 'edited', label: 'edited here' })
    expect(api.lossSources.value.trubLoss.label).toBe('from profile')
  })

  it('uses the defaults, labelled, with no equipment at all', async () => {
    const { api } = harness(null)
    await nextTick()

    expect(api.lossSources.value.evapRate.label).toBe('default')
    expect(api.lossSources.value.trubLoss.label).toBe('default')
    expect(api.waterLossParams.trubLoss).toBe(PLANNING_DEFAULTS.trubLoss)
  })

  it('estimates the fermenter volume on the same pre-boil base', async () => {
    const { api } = harness(LIVE_POT)
    await nextTick()

    // 70.5 L in: 56.7 L pre-boil, 51 L post-boil, 50 L into the fermenter.
    expect(api.estimatedFinalVolume.value).toBe('50.0')
  })
})

describe('what is typed on the Water card (#280)', () => {
  const litres = ({ api }: ReturnType<typeof harness>) => ({ ...api.waterValues })

  it('saves what was typed, with the size it was typed for, and nothing worked out', () => {
    const card = harness(LIVE_POT)
    card.api.waterValues.mashWater = 40
    expect(card.saves).toEqual([])
    card.api.saveWater()
    expect(card.saves).toEqual([{ mash_water_l: 40, batch_size_l: 50 }])
    // 70.5 L are needed; the sparge is the rest.
    expect(litres(card)).toEqual({ mashWater: 40, spargeWater: 30.5, totalWater: 70.5 })

    card.api.waterLossParams.trubLoss = 0
    card.api.saveWater()
    expect(card.saves[1]).toEqual({ mash_water_l: 40, trub_loss_l: 0, batch_size_l: 50 })
  })

  it('shows them again after a reload', () => {
    const card = harness(LIVE_POT, { plan: { mash_water_l: 40, evap_rate_pct_per_h: 8, batch_size_l: 50 } })
    expect(card.api.waterLossParams.evapRate).toBe(8)
    expect(card.api.lossSources.value.evapRate.label).toBe('edited here')
    // 51 L / 0.92 + 13.8 L = 69.2 L.
    expect(litres(card)).toEqual({ mashWater: 40, spargeWater: 29.2, totalWater: 69.2 })
    expect(card.api.waterNote.value).toEqual({ typed: 'litres', saved: true, typedForL: null, sizeMissing: false })
  })

  it('works out the rest around a typed sparge or total', () => {
    const card = harness(LIVE_POT)
    card.api.waterValues.spargeWater = 20
    expect(litres(card)).toEqual({ mashWater: 34.5, spargeWater: 20, totalWater: 54.5 })
    // "3", then "35": nothing is worked out from the half-typed figure.
    card.api.waterValues.totalWater = 3
    card.api.waterValues.totalWater = 35.2
    card.api.saveWater()
    expect(litres(card)).toEqual({ mashWater: 17.2, spargeWater: 18, totalWater: 35.2 })
    expect(card.saves).toEqual([{ total_water_l: 35.2, batch_size_l: 50 }])
  })

  it('lets the figure typed last win when the mash takes more than there is', () => {
    const card = harness(LIVE_POT, { plan: { total_water_l: 60, batch_size_l: 50 } })
    card.api.waterValues.mashWater = 65
    card.api.saveWater()
    expect(card.saves).toEqual([{ mash_water_l: 65, batch_size_l: 50 }])
    expect(litres(card)).toEqual({ mashWater: 65, spargeWater: 5.5, totalWater: 70.5 })
  })

  it('works a figure out again when its box is left empty, and all of them with Reset', () => {
    const card = harness(LIVE_POT, { plan: { mash_water_l: 40, evap_rate_pct_per_h: 8, batch_size_l: 50 } })
    card.api.waterLossParams.evapRate = '' as never
    expect(card.api.waterLossParams.evapRate).toBeNull()
    // While it is empty the pot's figure counts.
    expect(card.api.waterValues.totalWater).toBe(70.5)
    card.api.saveWater()
    expect(card.api.waterLossParams.evapRate).toBe(10)
    expect(card.saves).toEqual([{ mash_water_l: 40, batch_size_l: 50 }])
    card.api.resetWater()
    expect(card.saves[1]).toBeNull()
    expect(litres(card)).toEqual({ mashWater: 34.5, spargeWater: 36, totalWater: 70.5 })
  })

  it('takes over what another device saved, but not over a figure being typed', async () => {
    const card = harness(LIVE_POT)
    card.batch.value = { id: 1, water_plan: { mash_water_l: 40, batch_size_l: 50 } }
    await nextTick()
    expect(card.api.waterValues.mashWater).toBe(40)
    card.api.waterValues.mashWater = 41
    card.batch.value = { id: 1, water_plan: { mash_water_l: 30, batch_size_l: 50 } }
    await nextTick()
    expect(card.api.waterValues.mashWater).toBe(41)
    expect(card.api.waterNote.value.saved).toBe(false)
    card.batch.value = { id: 2, water_plan: null }
    await nextTick()
    expect(card.api.waterValues.mashWater).toBe(34.5)
  })

  it('keeps Reset when it is pressed before the save is answered', async () => {
    const card = harness(LIVE_POT)
    card.api.waterValues.mashWater = 40
    card.api.saveWater()
    card.api.resetWater()
    expect(card.saves).toEqual([{ mash_water_l: 40, batch_size_l: 50 }, null])
    for (const plan of card.saves as Plan[]) {
      card.batch.value = { id: 1, water_plan: plan }
      await nextTick()
      expect(card.api.waterValues.mashWater).toBe(34.5)
    }
    // And another device's save is followed again.
    card.batch.value = { id: 1, water_plan: { mash_water_l: 33, batch_size_l: 50 } }
    await nextTick()
    expect(card.api.waterValues.mashWater).toBe(33)
  })

  it('says that the litres were typed for another size', () => {
    const card = harness(LIVE_POT, { plan: { mash_water_l: 40, batch_size_l: 50 } })
    card.batchSize.value = 25
    expect(card.api.waterValues.mashWater).toBe(40)
    expect(card.api.waterNote.value.typedForL).toBe(50)
    card.api.waterValues.mashWater = 20
    expect(card.api.waterNote.value.typedForL).toBeNull()
  })
})

describe('water that cannot be known', () => {
  it('is not planned for a made-up 23 L when the batch has no size', () => {
    const { api } = harness(LIVE_POT, { size: null })
    expect({ ...api.waterValues }).toEqual({ mashWater: 34.5, spargeWater: null, totalWater: null })
    expect(api.estimatedFinalVolume.value).toBeNull()
    expect(api.waterNote.value.sizeMissing).toBe(true)
  })

  it('follows the grain while another size is typed', () => {
    const { api, grainKg, batchSize } = harness(LIVE_POT)
    batchSize.value = 25
    grainKg.value = 6.9
    // 26 L / 0.9 + 6.9 L = 35.8 L.
    expect({ ...api.waterValues }).toEqual({ mashWater: 17.3, spargeWater: 18.5, totalWater: 35.8 })
  })
})
