/**
 * The Tools page's calculator composables, on their own (#66).
 *
 * `useCalculatorRequest` is replaced by a recorder: it keeps the `body()`
 * each composable builds and hands back refs a test can fill in, so what is
 * checked here is each tab's own part -- which boxes it needs, the request it
 * would send, and how it prints the answer. The request handling itself
 * (debounce, ordering, stale answers) is useCalculatorRequest's, and the page
 * specs (tools*.spec.ts) drive the whole thing against the calculator
 * contract.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref, type Ref } from 'vue'

interface Recorded {
  path: string
  body: () => Record<string, unknown> | null
  result: Ref<any>
  loading: Ref<boolean>
  error: Ref<string | null>
}
const calls: Recorded[] = []

vi.mock('@/composables/useCalculatorRequest', () => ({
  useCalculatorRequest: (path: string, body: Recorded['body']) => {
    const call: Recorded = {
      path,
      body,
      result: ref(null),
      loading: ref(false),
      error: ref(null),
    }
    calls.push(call)
    return { result: call.result, loading: call.loading, error: call.error }
  },
}))

const { useAbvCalculator } = await import('@/composables/useAbvCalculator')
const { useIbuCalculator } = await import('@/composables/useIbuCalculator')
const { useColourCalculator } = await import('@/composables/useColourCalculator')
const { usePrimingSugarCalculator } = await import(
  '@/composables/usePrimingSugarCalculator'
)
const { useStrikeWaterCalculator } = await import(
  '@/composables/useStrikeWaterCalculator'
)
const { useDilutionCalculator } = await import('@/composables/useDilutionCalculator')
const { usePitchRateCalculator } = await import('@/composables/usePitchRateCalculator')
const { PITCH_RATES } = await import('@/lib/yeastPitch')
const { useHopDecayCalculator } = await import('@/composables/useHopDecayCalculator')

/** The one request the composable just set up. */
const last = () => calls[calls.length - 1]

beforeEach(() => {
  calls.length = 0
})

describe('useAbvCalculator', () => {
  it('asks the endpoint it is given with both gravities', () => {
    const calc = useAbvCalculator('/api/calculators/abv')
    expect(last().path).toBe('/api/calculators/abv')
    expect(last().body()).toEqual({ original_gravity: 1.05, final_gravity: 1.01 })
    expect(calc.abvMissing.value).toBeNull()
  })

  it('sends nothing and prints a dash while a box is empty', () => {
    const calc = useAbvCalculator('/x')
    last().result.value = { abv: 5.25 }
    ;(calc.fg as Ref<any>).value = ''
    expect(calc.abvMissing.value).toBe('Final Gravity')
    expect(last().body()).toBeNull()
    expect(calc.abv.value).toBe('-')
  })

  it('prints a dash, not the answer before, for a final gravity above the original', () => {
    const calc = useAbvCalculator('/x')
    last().result.value = { abv: 5.25 }
    calc.fg.value = 1.06
    expect(calc.abv.value).toBe('-')
    expect(calc.abvStale.value).toBe(false)
    calc.fg.value = 1.01
    expect([calc.abv.value, calc.abvStale.value]).toEqual(['5.25', true])
  })

  it('prints the answer to two places', () => {
    const calc = useAbvCalculator('/x')
    last().result.value = { abv: 5.2512 }
    expect(calc.abv.value).toBe('5.25')
  })
})

describe('useIbuCalculator', () => {
  it('sends grams and litres', () => {
    useIbuCalculator('/api/calculators/ibu')
    expect(last().body()).toEqual({
      alpha_acid: 12,
      weight_g: 28,
      boil_time_min: 60,
      batch_size_l: 20,
      gravity: 1.05,
      form: 'Pellet',
    })
  })

  it('names the first empty box in screen order', () => {
    const calc = useIbuCalculator('/x')
    ;(calc.boilGravity as Ref<any>).value = ''
    ;(calc.hopWeight as Ref<any>).value = ''
    expect(calc.ibuMissing.value).toBe('Hop Weight')
    expect(calc.ibu.value).toBe('-')
  })
})

describe('useColourCalculator', () => {
  it('sends the colour with its scale', () => {
    const calc = useColourCalculator('/api/calculators/srm')
    calc.grainColorUnit.value = 'lovibond'
    expect(last().body()).toEqual({
      grain_color: 6,
      color_unit: 'lovibond',
      grain_weight_kg: 4.5,
      batch_size_l: 20,
    })
  })

  it('shows no swatch and dashes without an answer', () => {
    const calc = useColourCalculator('/x')
    expect(calc.srmColor.value).toBe('transparent')
    expect(calc.ebc.value).toBe('-')
    last().result.value = { srm: 4.66, ebc: 9.18 }
    expect(calc.ebc.value).toBe('9.2')
    expect(calc.srm.value).toBe('4.7')
    expect(calc.srmColor.value).not.toBe('transparent')
  })

  it('drops a held answer while a box is empty', () => {
    const calc = useColourCalculator('/x')
    last().result.value = { srm: 4.66, ebc: 9.18 }
    ;(calc.batchSizeSRM as Ref<any>).value = ''
    expect(calc.colourMissing.value).toBe('Batch Size')
    expect(calc.ebc.value).toBe('-')
    expect(calc.srmColor.value).toBe('transparent')
  })
})

describe('usePrimingSugarCalculator', () => {
  it('sends the form when it is complete', () => {
    usePrimingSugarCalculator('/api/calculators/priming-sugar')
    expect(last().body()).toEqual({
      volume_l: 19,
      carbonation_level: 2.4,
      temp_c: 20, pressure_psi: 0,
      sugar_type: 'table',
    })
  })

  it('waits while a box is empty or a volume is zero', () => {
    const calc = usePrimingSugarCalculator('/x')
    calc.batchVolume.value = 0
    expect(last().body()).toBeNull()
    calc.batchVolume.value = 19
    calc.temperature.value = Number.NaN
    expect(last().body()).toBeNull()
  })

  it('explains a zero answer instead of printing a bare 0', () => {
    const calc = usePrimingSugarCalculator('/x')
    last().result.value = {
      grams: 0,
      oz: 0,
      residual_co2_volumes: 2.61,
      co2_volumes_to_add: 0,
    }
    expect(calc.primingGrams.value).toBe('0')
    expect(calc.primingNote.value).toContain('still holds 2.61 volumes')
    expect(calc.primingNote.value).toContain('above your 2.4 volume target')
  })

  it('has no note when sugar is needed', () => {
    const calc = usePrimingSugarCalculator('/x')
    expect(calc.primingGrams.value).toBe('-')
    last().result.value = {
      grams: 111.4,
      oz: 3.93,
      residual_co2_volumes: 0.86,
      co2_volumes_to_add: 1.54,
    }
    expect(calc.primingGrams.value).toBe('111')
    expect(calc.primingOz.value).toBe('3.9')
    expect(calc.primingNote.value).toBeNull()
  })
})

describe('useStrikeWaterCalculator', () => {
  it('sends the mash and grain figures', () => {
    useStrikeWaterCalculator('/api/calculators/strike-water')
    expect(last().body()).toEqual({
      grain_weight_kg: 5,
      mash_temp_c: 67,
      grain_temp_c: 20,
      water_to_grain_ratio: 3,
    })
  })

  it('prints both figures, or dashes', () => {
    const calc = useStrikeWaterCalculator('/x')
    expect(calc.strikeWater.value).toEqual({ volume: '-', temperature: '-' })
    last().result.value = { volume_l: 15, temperature_c: 73.42 }
    expect(calc.strikeWater.value).toEqual({ volume: '15.0', temperature: '73.4' })
  })

  it('leaves no figure when the water would have to boil (#259)', () => {
    const calc = useStrikeWaterCalculator('/x')
    last().result.value = { volume_l: 15, temperature_c: 73.42 }
    last().error.value = 'The water would have to be 113 °C.'
    expect(calc.strikeWater.value).toEqual({ volume: '-', temperature: '-' })
  })
})

describe('useDilutionCalculator', () => {
  it('sends the gravities and volume', () => {
    useDilutionCalculator('/api/calculators/dilution')
    expect(last().body()).toEqual({
      current_og: 1.06,
      current_volume_l: 20,
      target_og: 1.05,
    })
  })

  it('does not ask when a gravity is at or below 1.000', () => {
    const calc = useDilutionCalculator('/x')
    last().result.value = { water_to_add_l: 4, final_volume_l: 24 }
    calc.targetGravityDilute.value = 1
    expect(calc.dilutionImpossible.value).toBe(true)
    expect(last().body()).toBeNull()
    expect(calc.dilutionWater.value).toEqual({ volume: '-', finalVolume: '-' })
  })

  it('calls an empty box missing, not impossible', () => {
    const calc = useDilutionCalculator('/x')
    ;(calc.currentGravity as Ref<any>).value = ''
    expect(calc.dilutionMissing.value).toBe('Current Gravity')
    expect(calc.dilutionImpossible.value).toBe(false)
  })
})

describe('usePitchRateCalculator', () => {
  it('sends the pitch rate and how the yeast is sold', () => {
    const calc = usePitchRateCalculator('/api/calculators/yeast-starter')
    expect(last().body()).toEqual({
      og: 1.05,
      volume_l: 20,
      yeast_age_months: 0,
      pitch_rate: PITCH_RATES.ale,
      yeast_form: 'liquid',
      cells_per_package_billions: 100,
    })
    calc.pitchRate.value = PITCH_RATES.lager
    calc.yeastPack.value = 'dry'
    expect(last().body()).toEqual({ og: 1.05, volume_l: 20, yeast_age_months: 0, pitch_rate: 1.5, yeast_form: 'dry' })
  })
})

describe('useHopDecayCalculator', () => {
  it('sends the dose only when both dose boxes are above zero', () => {
    const calc = useHopDecayCalculator('/api/calculators/hop-decay')
    expect(last().body()).toEqual({
      original_alpha: 12,
      hsi_pct: 30,
      days_stored: 182,
      storage_temp_c: 20,
      recipe_weight: 28,
      recipe_ref_alpha: 12,
    })
    calc.hopRecipeWeight.value = 0
    expect(last().body()).not.toHaveProperty('recipe_weight')
    ;(calc.hopRecipeWeight as Ref<any>).value = ''
    expect(last().body()).not.toHaveProperty('recipe_weight')
  })

  it('prints the current alpha, what remains and the dose', () => {
    const calc = useHopDecayCalculator('/x')
    expect(calc.hopRemaining.value).toBe('-')
    expect(calc.hopDose.value).toBeNull()
    last().result.value = {
      current_alpha: 8.414,
      decay_factor: 0.7012,
      compensated_weight: 39.95,
      compensation_factor: 1.4268,
    }
    expect(calc.hopCurrentAlpha.value).toBe('8.41')
    expect(calc.hopRemaining.value).toBe('70')
    expect(calc.hopDose.value).toEqual({ weight: '40.0', factor: '1.43' })
  })

  it('shows no dose when the answer carries none', () => {
    const calc = useHopDecayCalculator('/x')
    last().result.value = {
      current_alpha: 8.4,
      decay_factor: 0.7,
      compensated_weight: null,
      compensation_factor: null,
    }
    expect(calc.hopDose.value).toBeNull()
  })
})
