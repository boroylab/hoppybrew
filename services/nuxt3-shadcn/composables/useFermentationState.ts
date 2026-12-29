/**
 * Where a batch's fermentation stands, as the server sees it
 * (`GET /batches/{id}/fermentation-state`), and the brewer's word that a high
 * final gravity is right for this beer.
 *
 * The packaging sheet's check carries the same answer (`fermentation`), from
 * the same function, so the page and the sheet cannot disagree.
 */
import { ref } from 'vue'
import { requestApiJson, useApi } from '@/composables/useApi'
import { useLatestRequest } from '@/composables/useLatestRequest'

export type FermentationStateKey =
  | 'no_reading'
  | 'working'
  | 'above_expected'
  | 'stopped_high'
  | 'measure_again'
  | 'end_not_known'
  | 'finished'

export interface FermentationState {
  /** Null: something else says it (a cider that can ferment again). */
  key: FermentationStateKey | null
  says: string | null
  /** Whether bottling it now is a risk. */
  warning: boolean
  /** What to do about a beer that is stuck. */
  advice: string | null
  gravity: number | null
  expected_fg: number | null
  /** The final gravity the brewer called right. */
  right_fg: number | null
  can_be_right: boolean
  co2_to_come: number | null
  measure_again_at: string | null
}

export function useFermentationState(batchId: () => number | string) {
  const { buildUrl } = useApiConfig()
  const latest = useLatestRequest()
  const state = ref<FermentationState | null>(null)

  async function fetchState() {
    const { value, stale } = await latest.run(() =>
      requestApiJson<FermentationState>(buildUrl(`/batches/${batchId()}/fermentation-state`)).catch(
        // The readings still show without it.
        () => null
      )
    )
    if (!stale) state.value = value && typeof value === 'object' && 'says' in value ? value : null
  }

  return { state, fetchState }
}

/** "This is right for this beer", and taking it back. Each answers whether it was saved. */
export function useRightFinalGravity(batchId: () => number | string) {
  const { put, delete: del } = useApi()
  const saving = ref(false)

  async function run(save: () => Promise<{ error: { value: string | null } }>) {
    if (saving.value) return false
    saving.value = true
    const { error } = await save()
    saving.value = false
    return !error.value
  }

  return {
    saving,
    sayRight: (gravity: number) =>
      run(() => put(`/batches/${batchId()}/right-final-gravity`, { gravity: Number(gravity.toFixed(3)) })),
    takeBack: () => run(() => del(`/batches/${batchId()}/right-final-gravity`)),
  }
}
