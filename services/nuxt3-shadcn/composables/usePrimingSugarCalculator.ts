/**
 * The Priming tab on the Tools page, asked of
 * `POST /api/calculators/priming-sugar`.
 *
 * The first tab to ask the backend (#398): its own copy of the maths fed a
 * Celsius temperature to a polynomial that takes Fahrenheit and returned about
 * 20 g where 111 g is right. The request handling it grew then -- debounce,
 * newest-reply-wins, keep the last good answer on a failure -- is what
 * useCalculatorRequest is, so the other tabs share it.
 *
 * Extracted from pages/tools.vue (#66). The page calls this once and keeps
 * the state, so it survives switching tabs.
 *
 * `path` is the endpoint, passed in by the page: the shared calculator
 * contract names pages/tools.vue for it, and the backend's contract test
 * checks that the page really calls it.
 */
import { computed, ref } from 'vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { POSSIBLE, missingInput } from '@/composables/useCalculators'
import { tx } from '@/lib/translate'

export interface PrimingSugarResponse {
  grams: number
  oz: number
  residual_co2_volumes: number
  co2_volumes_to_add: number
}

/** What a kitchen scale shows, on every page: whole grams, tenths for a few bottles. */
export const shownSugarGrams = (grams: number): number =>
  grams < 10 ? Math.round(grams * 10) / 10 : Math.round(grams)

export function usePrimingSugarCalculator(path: string) {
  const batchVolume = ref<number>(19.0) // Liters
  const desiredCO2 = ref<number>(2.4) // volumes
  const temperature = ref<number>(20) // Celsius
  const sugarType = ref<string>('table')
  /** psi in the fermenter; empty is an airlock. */
  const pressure = ref<number | null>(null)

  // Asking with an empty box, or for 24 volumes, only earns a 422 telling us
  // what we already know, so it is said here and nothing is asked.
  const primingMissing = computed(() =>
    missingInput(
      {
        [tx('Batch Volume')]: batchVolume.value,
        [tx('Desired CO₂')]: desiredCO2.value,
        [tx('Warmest temperature')]: temperature.value,
        [tx('Pressure in the fermenter (psi)')]: pressure.value ?? 0,
      },
      {
        [tx('Batch Volume')]: POSSIBLE.volume,
        [tx('Desired CO₂')]: POSSIBLE.co2Volumes,
        [tx('Warmest temperature')]: POSSIBLE.beerTemperature,
        [tx('Pressure in the fermenter (psi)')]: POSSIBLE.fermenterPsi,
      }
    )
  )

  const {
    result: primingSugar,
    loading: primingLoading,
    error: primingError,
  } = useCalculatorRequest<PrimingSugarResponse>(
    path,
    () => {
      if (primingMissing.value) return null
      return {
        volume_l: batchVolume.value,
        carbonation_level: desiredCO2.value,
        temp_c: temperature.value,
        pressure_psi: pressure.value ?? 0,
        sugar_type: sugarType.value,
      }
    }
  )

  /** Grams and ounces as the panel shows them, or a dash when we have nothing. */
  const primingGrams = computed(() =>
    primingSugar.value ? String(shownSugarGrams(primingSugar.value.grams)) : '-'
  )
  const primingOz = computed(() =>
    primingSugar.value ? primingSugar.value.oz.toFixed(1) : '-'
  )

  /**
   * Why the answer is zero, when it is zero.
   *
   * A target below what the beer already holds needs no sugar at all. Showing a
   * bare 0 there looks like a bug; this says what happened and what to do.
   */
  const primingNote = computed(() => {
    const result = primingSugar.value
    if (!result || result.grams > 0) return null
    return (
      tx('After {0} °C your beer still holds {1} volumes of CO2, which is at or above your {2} volume target. No priming sugar is needed. Raise the target above {1} volumes to get a figure.', [temperature.value, result.residual_co2_volumes.toFixed(2), desiredCO2.value])
    )
  })

  return {
    batchVolume,
    desiredCO2,
    temperature,
    pressure,
    sugarType,
    primingMissing,
    primingSugar,
    primingLoading,
    primingError,
    primingGrams,
    primingOz,
    primingNote,
  }
}
