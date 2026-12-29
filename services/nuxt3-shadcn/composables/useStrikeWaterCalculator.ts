/**
 * The Strike Water tab on the Tools page, asked of
 * `POST /api/calculators/strike-water`.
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
import { POSSIBLE, missingInput, formatResult } from '@/composables/useCalculators'
import { tx } from '@/lib/translate'

export function useStrikeWaterCalculator(path: string) {
  const grainTemp = ref<number>(20) // Celsius
  const targetTemp = ref<number>(67) // Celsius
  const grainWeightKg = ref<number>(5.0)
  const waterToGrainRatio = ref<number>(3.0) // L/kg

  const strikeMissing = computed(() =>
    missingInput(
      {
        [tx('Grain Temperature')]: grainTemp.value,
        [tx('Target Mash Temperature')]: targetTemp.value,
        [tx('Grain Weight')]: grainWeightKg.value,
        [tx('Water to Grain Ratio')]: waterToGrainRatio.value,
      },
      {
        [tx('Grain Temperature')]: POSSIBLE.grainTemperature,
        [tx('Target Mash Temperature')]: POSSIBLE.mashTemperature,
        [tx('Water to Grain Ratio')]: POSSIBLE.mashThickness,
      }
    )
  )
  const {
    result: strikeResult,
    loading: strikeLoading,
    error: strikeError,
  } = useCalculatorRequest<{ volume_l: number; temperature_c: number }>(
    path,
    () =>
      strikeMissing.value
        ? null
        : {
            grain_weight_kg: grainWeightKg.value,
            mash_temp_c: targetTemp.value,
            grain_temp_c: grainTemp.value,
            water_to_grain_ratio: waterToGrainRatio.value,
          }
  )
  const strikeWater = computed(() => {
    // Water above boiling is refused: no figure then, not the previous one.
    const r = strikeMissing.value || strikeError.value ? null : strikeResult.value
    return {
      volume: formatResult(r?.volume_l, 1),
      temperature: formatResult(r?.temperature_c, 1),
    }
  })

  return {
    grainTemp,
    targetTemp,
    grainWeightKg,
    waterToGrainRatio,
    strikeMissing,
    strikeResult,
    strikeLoading,
    strikeError,
    strikeWater,
  }
}
