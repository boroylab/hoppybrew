/**
 * The Water Adjust tab's logic, on its own (#66): the salt bookkeeping that
 * stays in the browser (waterSalts.ts) and the state and mash pH request
 * around it (useWaterAdjustment.ts).
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref, type Ref } from 'vue'
import {
  BREWING_SALTS,
  ION_LABELS,
  computeWaterAdjustments,
  waterMisses,
  type WaterIonProfile,
} from '@/composables/waterSalts'

let request: {
  path: string
  body: () => any
  result: Ref<any>
}

vi.mock('@/composables/useCalculatorRequest', () => ({
  useCalculatorRequest: (path: string, body: () => any) => {
    request = { path, body, result: ref(null) }
    return { result: request.result, loading: ref(false), error: ref(null) }
  },
}))

const { useWaterAdjustment } = await import('@/composables/useWaterAdjustment')

const water = (overrides: Partial<WaterIonProfile> = {}): WaterIonProfile => ({
  calcium: 50,
  magnesium: 10,
  sodium: 15,
  chloride: 60,
  sulfate: 120,
  bicarbonate: 80,
  ...overrides,
})

describe('computeWaterAdjustments', () => {
  it('adds nothing when the target is the source', () => {
    const { salts, finalWater } = computeWaterAdjustments(water(), water(), 20)
    expect(Object.values(salts).every((g) => g === 0)).toBe(true)
    expect(finalWater).toEqual(water())
  })

  it('uses gypsum for calcium and sulfate together', () => {
    // 1 g of gypsum in a litre gives 233 mg of calcium and 558 mg of sulfate.
    const { salts, finalWater } = computeWaterAdjustments(
      water(),
      water({ calcium: 73.3, sulfate: 175.8 }),
      10
    )
    expect(salts.gypsum).toBeCloseTo(1, 6)
    expect(finalWater.calcium).toBeCloseTo(73.3, 6)
    expect(finalWater.sulfate).toBeCloseTo(175.8, 6)
    expect(salts.calcium_chloride).toBe(0)
  })

  it('prefers baking soda when sodium and bicarbonate are both short', () => {
    const { salts } = computeWaterAdjustments(
      water(),
      water({ sodium: 42.4, bicarbonate: 152.6 }),
      1
    )
    expect(salts.baking_soda).toBeCloseTo(0.1, 6)
    expect(salts.table_salt).toBeCloseTo(0, 6)
  })

  it('uses table salt for sodium when bicarbonate is not wanted', () => {
    const { salts, finalWater } = computeWaterAdjustments(
      water(),
      water({ sodium: 54.3 }),
      2
    )
    expect(salts.table_salt).toBeCloseTo(0.2, 6)
    expect(finalWater.chloride).toBeCloseTo(60 + 60.7, 6)
  })

  it('asks for 2.16 g of gypsum with the numbers the tab opens with', () => {
    // 80 ppm of sulfate in 20 L is 1.6 g. 5 ppm of magnesium takes 1.01 g of Epsom
    // salt, with 0.39 g of sulfate in it, and gypsum is 55.8 % sulfate.
    const { salts } = computeWaterAdjustments(
      water(),
      water({ calcium: 100, magnesium: 15, sodium: 20, chloride: 100, sulfate: 200, bicarbonate: 40 }),
      20
    )
    expect(salts.gypsum).toBeCloseTo(2.16, 2)
  })

  // The amounts, put back into the water by their chemistry: grams / litres x
  // the share of the ion in the salt. Atomic weights: IUPAC.
  it('gives the water it shows', () => {
    const Ca = 40.078
    const Mg = 24.305
    const Na = 22.99
    const Cl = 35.45
    const SO4 = 96.06
    const HCO3 = 61.016
    const H2O = 18.015
    const litres = 20
    for (const target of [
      { calcium: 100, magnesium: 15, sodium: 20, chloride: 100, sulfate: 200, bicarbonate: 40 },
      { calcium: 150, magnesium: 10, sodium: 60, chloride: 150, sulfate: 120, bicarbonate: 180 },
    ]) {
      const source = water()
      const { salts, finalWater } = computeWaterAdjustments(source, target, litres)
      const ppm = (grams: number, part: number, whole: number) => ((grams / litres) * 1000 * part) / whole
      const gypsum = Ca + SO4 + 2 * H2O
      const chloride = Ca + 2 * Cl + 2 * H2O // the dihydrate, as it is sold
      const epsom = Mg + SO4 + 7 * H2O
      const near = (shown: number, real: number) => expect(Math.abs(shown - real)).toBeLessThan(1)
      near(finalWater.calcium, source.calcium + ppm(salts.gypsum, Ca, gypsum) + ppm(salts.calcium_chloride, Ca, chloride))
      near(finalWater.magnesium, source.magnesium + ppm(salts.epsom, Mg, epsom))
      near(finalWater.sulfate, source.sulfate + ppm(salts.gypsum, SO4, gypsum) + ppm(salts.epsom, SO4, epsom))
      near(finalWater.chloride, source.chloride + ppm(salts.calcium_chloride, 2 * Cl, chloride) + ppm(salts.table_salt, Cl, Na + Cl))
      near(finalWater.sodium, source.sodium + ppm(salts.table_salt, Na, Na + Cl) + ppm(salts.baking_soda, Na, Na + HCO3))
      near(finalWater.bicarbonate, source.bicarbonate + ppm(salts.baking_soda, HCO3, Na + HCO3))
    }
  })

  const none = { calcium: 0, magnesium: 0, sodium: 0, chloride: 0, sulfate: 0, bicarbonate: 0 }

  it('counts the sulfate of the Epsom salt before it adds gypsum (#340)', () => {
    // 2 g of each in 20 L, by the molar masses: Ca 23.3 + 27.3, Mg 9.9, Cl 48.2, SO4 55.8 + 39.0.
    const { salts, finalWater } = computeWaterAdjustments(
      none,
      { ...none, calcium: 50.6, magnesium: 9.9, chloride: 48.2, sulfate: 94.8 },
      20
    )
    for (const salt of ['gypsum', 'calcium_chloride', 'epsom']) expect(salts[salt], salt).toBeCloseTo(2, 1)
    expect(finalWater.sulfate).toBeCloseTo(94.8, 0)
    expect(finalWater.chloride).toBeCloseTo(48.2, 0)
  })

  it('reaches every water that its own salts can make', () => {
    // What 1 g/L of each gives, in ppm: calcium, magnesium, sodium, chloride, sulfate, bicarbonate.
    const gives: Record<string, number[]> = {
      gypsum: [233, 0, 0, 0, 558, 0],
      calcium_chloride: [273, 0, 0, 482, 0, 0],
      epsom: [0, 99, 0, 0, 390, 0],
      table_salt: [0, 0, 393, 607, 0, 0],
      baking_soda: [0, 0, 274, 0, 0, 726],
    }
    const amounts = [0, 0.05, 0.2]
    for (let mix = 0; mix < 3 ** 5; mix++) {
      const grams = Object.keys(gives).map((_, i) => amounts[Math.floor(mix / 3 ** i) % 3]!)
      const ppm = (ion: number) => Object.values(gives).reduce((sum, salt, i) => sum + salt[ion]! * grams[i]!, 0)
      const target = {
        calcium: ppm(0), magnesium: ppm(1), sodium: ppm(2), chloride: ppm(3), sulfate: ppm(4), bicarbonate: ppm(5),
      }
      const { finalWater } = computeWaterAdjustments(none, target, 20)
      for (const ion of Object.keys(target) as (keyof WaterIonProfile)[]) {
        expect(finalWater[ion], `${ion} of ${grams.join(' ')}`).toBeCloseTo(target[ion], 6)
      }
    }
  })

  it('names every salt it can add', () => {
    const { salts } = computeWaterAdjustments(water(), water(), 20)
    for (const key of Object.keys(salts)) {
      expect(BREWING_SALTS[key as keyof typeof BREWING_SALTS].name).toBeTruthy()
    }
  })
})

describe('waterMisses (#264)', () => {
  const misses = (source: WaterIonProfile, target: WaterIonProfile) =>
    waterMisses(source, target, computeWaterAdjustments(source, target, 20).finalWater)
  const figures = (...args: Parameters<typeof misses>) =>
    Object.fromEntries(misses(...args).map((miss) => [miss.ion, [miss.reached, miss.target]]))

  it('has nothing to say when every target is reached', () => {
    expect(misses(water(), water())).toEqual([])
    expect(misses(water(), water({ calcium: 73.3, sulfate: 175.8 }))).toEqual([])
  })

  it('names what the numbers the tab opens with do not reach', () => {
    const target = water({ calcium: 100, magnesium: 15, sodium: 20, chloride: 100, sulfate: 200, bicarbonate: 40 })
    expect(figures(water(), target)).toEqual({ calcium: [93, 100], bicarbonate: [80, 40] })
    // 93 for 100 is as close as a water report and a scale get.
    expect(misses(water(), target).filter((miss) => !miss.close).map((miss) => miss.ion)).toEqual(['bicarbonate'])
    const help = Object.fromEntries(misses(water(), target).map((miss) => [miss.ion, miss.help]))
    // More than the water should have: only taking it out helps.
    expect(help.bicarbonate).toMatch(/acid.*dilute/)
    expect(help.calcium).toMatch(/gypsum or calcium chloride/)
  })

  it('says that soft water does not get to 150 ppm of bicarbonate', () => {
    const soft = { calcium: 5, magnesium: 1, sodium: 5, chloride: 5, sulfate: 5, bicarbonate: 10 }
    expect(figures(soft, { ...soft, sodium: 15, bicarbonate: 150 })).toEqual({ bicarbonate: [36, 150] })
  })

  it('has advice for every figure, over and under', () => {
    for (const ion of Object.keys(ION_LABELS) as (keyof WaterIonProfile)[]) {
      const over = misses(water({ [ion]: 300 }), water())
      expect(over.map((miss) => miss.ion)).toEqual([ion])
      expect(over[0].help).toMatch(/dilute|acid/i)
    }
    // A salt that brings two things stops at the first one reached.
    expect(figures(water(), water({ calcium: 100 }))).toEqual({ calcium: [50, 100] })
    expect(figures(water(), water({ sulfate: 200 }))).toEqual({ sulfate: [120, 200] })
    expect(figures(water(), water({ chloride: 100 }))).toEqual({ chloride: [60, 100] })
  })
})

describe('useWaterAdjustment', () => {
  beforeEach(() => {
    request = undefined as any
  })

  it('asks the endpoint it is given for the adjusted water and grain bill', () => {
    const w = useWaterAdjustment('/api/calculators/water-chemistry')
    expect(request.path).toBe('/api/calculators/water-chemistry')
    const body = request.body()
    expect(body.water_profile).toEqual(w.waterAdjustments.value.finalWater)
    expect(body.grist).toEqual([{ weight_kg: 5, color: 3.5, name: 'Pilsner malt' }])
    expect(body).toMatchObject({ color_unit: 'ebc', mash_water_l: 20, target_ph: 5.4 })
  })

  it('leaves an unnamed malt nameless rather than sending ""', () => {
    const w = useWaterAdjustment('/x')
    w.addMashMalt()
    expect(w.mashGrist.value[1]).toEqual({ name: '', weight_kg: 0.5, color: 120 })
    expect(request.body().grist[1]).toEqual({ weight_kg: 0.5, color: 120 })
  })

  it('names the first empty box, malts last', () => {
    const w = useWaterAdjustment('/x')
    expect(w.waterMissing.value).toBeNull()
    ;(w.mashGrist.value[0] as any).color = ''
    expect(w.waterMissing.value).toBe('Malt 1 Colour')
    ;(w.targetWater.value as any).sulfate = ''
    expect(w.targetMisses.value).toEqual([])
    expect(w.waterMissing.value).toBe(`Target ${ION_LABELS.sulfate}`)
    expect(request.body()).toBeNull()
  })

  it('sends nothing with no malt, and says to add one', () => {
    const w = useWaterAdjustment('/x')
    w.removeMashMalt(0)
    expect(w.mashGrist.value).toEqual([])
    expect(request.body()).toBeNull()
    expect(w.mashPhVerdict.value).toBe('Add a malt')
  })

  it('reads the estimate against the 5.2-5.6 range', () => {
    const w = useWaterAdjustment('/x')
    expect(w.mashPH.value).toBe('-')
    request.result.value = { estimated_ph: 5.734 }
    expect(w.mashPH.value).toBe('5.73')
    expect(w.mashPhVerdict.value).toBe('Outside 5.2-5.6')
    request.result.value = { estimated_ph: 5.4 }
    expect(w.mashPhVerdict.value).toBe('In the 5.2-5.6 range')
  })
})
