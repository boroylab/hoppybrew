/**
 * The ABV tab on the Tools page: original and final gravity in, alcohol by
 * volume out, asked of `POST /api/calculators/abv` (#428).
 *
 * Extracted from pages/tools.vue (#66). The page calls this once and keeps
 * the state, so it survives switching tabs (Radix unmounts the inactive tab).
 *
 * `path` is the endpoint, passed in by the page: the shared calculator
 * contract names pages/tools.vue for it, and the backend's contract test
 * checks that the page really calls it.
 */
import { computed, ref } from 'vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { POSSIBLE, missingInput, formatResult } from '@/composables/useCalculators'
import { tx } from '@/lib/translate'

export function useAbvCalculator(path: string) {
  const og = ref<number>(1.05)
  const fg = ref<number>(1.01)
  const abvMissing = computed(() =>
    missingInput(
      { [tx('Original Gravity')]: og.value, [tx('Final Gravity')]: fg.value },
      { [tx('Original Gravity')]: POSSIBLE.gravity, [tx('Final Gravity')]: POSSIBLE.gravity }
    )
  )
  /** Nothing has fermented yet: no alcohol, and nothing to ask. */
  const unfermented = computed(() => Number(fg.value) === Number(og.value))
  const {
    result: abvResult,
    loading: abvLoading,
    error: abvError,
  } = useCalculatorRequest<{ abv: number }>(path, () =>
    abvMissing.value || unfermented.value
      ? null
      : { original_gravity: og.value, final_gravity: fg.value }
  )
  // The answer before is not about these two: no beer ends above where it began.
  const refused = computed(() => Number(fg.value) > Number(og.value))
  const abv = computed(() =>
    abvMissing.value || refused.value ? '-' : formatResult(unfermented.value ? 0 : abvResult.value?.abv, 2)
  )
  /** An earlier answer is still shown, for when the server gives none. */
  const abvStale = computed(() => !!abvResult.value && !refused.value)

  return { og, fg, abvMissing, abvResult, abvLoading, abvError, abvStale, abv }
}
