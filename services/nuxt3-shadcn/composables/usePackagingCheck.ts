/**
 * What the save would warn about, while the packaging sheet is filled in (#248).
 *
 * `POST /batches/{id}/packaging-check` takes the sheet as the save sends it,
 * writes nothing, and answers with the save's own two sentences: a beer that
 * has not finished fermenting, and too much CO2. Asked on open and 300 ms
 * after the last change. It never holds up the save, and says nothing when
 * it cannot be asked (a half-typed figure, no connection).
 */
import { onBeforeUnmount, ref, watch } from 'vue'
import { useApi } from '@/composables/useApi'
import { useLatestRequest } from '@/composables/useLatestRequest'
import type { BatchPackagePayload } from '@/composables/useBatches'
import type { FermentationState } from '@/composables/useFermentationState'
import { fromServer } from '@/lib/translateServer'

export interface PackagingCheck {
  /** Where the beer stands, as the fermentation page says it. */
  fermentation?: FermentationState | null
  fermentation_warning?: string | null
  /** No gravity is recorded at all; the move into conditioning asks about it too. */
  no_gravity_warning?: string | null
  carbonation_warning?: string | null
  /** What the readings or the plan say the fermenter was under. */
  fermentation_pressure_psi?: number | null
}

const sentence = (text: unknown) => (typeof text === 'string' && text ? fromServer(text) : null)

export function usePackagingCheck(
  batchId: () => unknown,
  payload: () => BatchPackagePayload,
  /** Packaged already: whether it had finished is no longer a question. */
  recordOnly: () => boolean = () => false
) {
  const { post } = useApi()
  const latest = useLatestRequest()
  const fermentation = ref<FermentationState | null>(null)
  const fermentationWarning = ref<string | null>(null)
  const carbonationWarning = ref<string | null>(null)
  const fermentationPressure = ref<number | null>(null)
  let timer: ReturnType<typeof setTimeout> | undefined
  let open = false

  async function ask() {
    const { value, stale } = await latest.run(() =>
      post<PackagingCheck>(`/batches/${batchId()}/packaging-check`, payload(), {
        toastOnError: false,
      })
    )
    if (stale) return
    const answer = value.data.value
    // The gravity warning is about the readings: a slip in another box does
    // not take it away. The other one is about the boxes themselves.
    if (answer) {
      fermentation.value = answer.fermentation ?? null
      fermentationWarning.value = sentence(
        answer.fermentation_warning || (recordOnly() ? null : answer.no_gravity_warning)
      )
      fermentationPressure.value = answer.fermentation_pressure_psi ?? null
    }
    carbonationWarning.value = sentence(answer?.carbonation_warning)
  }

  function schedule() {
    if (timer) clearTimeout(timer)
    timer = open ? setTimeout(ask, 300) : undefined
  }

  // As text: the payload is a new object every time, its content is not.
  watch(() => JSON.stringify(payload()), schedule)

  /** Nothing asked for before the close may land in the next session. */
  function stopCheck() {
    open = false
    if (timer) clearTimeout(timer)
    timer = undefined
    latest.discardInFlight()
  }

  function startCheck() {
    stopCheck()
    fermentation.value = null
    fermentationWarning.value = null
    carbonationWarning.value = null
    fermentationPressure.value = null
    open = true
    schedule()
  }

  onBeforeUnmount(stopCheck)

  return { fermentation, askAgain: ask, fermentationWarning, carbonationWarning, fermentationPressure, startCheck, stopCheck }
}
