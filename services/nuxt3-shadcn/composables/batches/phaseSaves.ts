/**
 * The saves of the batch phases (an amount, a scale, the conditioning, volume
 * and packaging records) and the workflow reads.
 *
 * Internal to `composables/useBatches`, which is the public face of these
 * modules and re-exports what callers use. This folder is not auto-imported
 * by Nuxt (only the top level of `composables/` is).
 */

import { ref, shallowRef, type Ref } from 'vue'
import type {
  Batch,
  BatchBrewVolumesPayload,
  BatchCarbonationPlanPayload,
  BatchConditioningPayload,
  BatchIngredientKind,
  BatchPackagePayload,
  BatchPackagedCo2Payload,
  BatchPackageResult,
  BatchSaveResult,
  IngredientAmountBase,
  PackageDefaults,
  PlanningBase,
  ValidTransitions,
  WorkflowHistoryEntry,
} from './types'
import { GIVE_UP_MS, maySendAgain } from '@/composables/useApi'
import type { batchDirectWrites } from './directWrites'
import { changedElsewhere, changesFrom } from '@/lib/changes'
import { tx } from '@/lib/translate'

export interface BatchPhaseSavesContext {
  api: ReturnType<typeof useApi>
  currentBatch: Ref<Batch | null>
  adoptSaved: (id: string | number, saved: Batch) => void
  showSaved: (id: string | number, saved: Batch) => void
  sendIngredientAmount: ReturnType<typeof batchDirectWrites>['sendIngredientAmount']
}

export function batchPhaseSaves({ api, currentBatch, adoptSaved, showSaved, sendIngredientAmount }: BatchPhaseSavesContext) {
  /**
   * Save one amount on one of the batch's own ingredient rows (#604).
   *
   * The planning card's malt and hop boxes changed the page only. The batch
   * route is used rather than `PUT /inventory/hops/{id}`, which replaces the
   * whole row and does not check that the row is this batch's.
   *
   * The shared `loading` and `error` are left alone, like `packageBatch`:
   * `loading` swaps the whole batch page for a spinner, which would unmount
   * the card -- and the next amount box, with the focus in it -- on every
   * save, and any value of `error` is rendered as a failed page load.
   * No toast here, because the caller words it and puts the old amount back,
   * or keeps the new one when nobody answered (`unanswered`).
   *
   * `base` is what the page showed when the amount was typed. When the batch is
   * something else by now nothing is saved, and the caller looks again and asks.
   */
  async function saveIngredientAmount(
    id: string | number,
    kind: BatchIngredientKind,
    ingredientId: number,
    amount: number,
    base?: IngredientAmountBase
  ): Promise<BatchSaveResult> {
    // A request over a connection that is gone may hang for minutes.
    const connection = new AbortController()
    const giveUp = setTimeout(() => connection.abort(), GIVE_UP_MS)
    try {
      const saved = await sendIngredientAmount(id, kind, ingredientId, amount, base, connection.signal)
      if (!saved) return { batch: null, error: tx('The amount was not saved.') }
      adoptSaved(id, saved)
      return { batch: saved, error: null }
    } catch (error) {
      return {
        batch: null,
        error: (error instanceof Error && error.message) || tx('The amount was not saved.'),
        ...(maySendAgain(error) ? { unanswered: true } : {}),
      }
    } finally {
      clearTimeout(giveUp)
    }
  }

  /**
   * Scale the batch to a new size (#604): the server multiplies every malt,
   * hop and misc amount and saves them with the size in one transaction.
   *
   * "Apply scaling" used to `PUT` the size alone, so the scaled amounts were
   * on the page only and a reload showed the recipe's amounts beside the new
   * size. `loading`, `error` and the toast are left alone for the reasons
   * given on `saveIngredientAmount`.
   */
  async function scale(
    id: string | number,
    targetBatchSize: number,
    base?: PlanningBase
  ): Promise<BatchSaveResult> {
    const response = await api.post<Batch>(
      `/batches/${id}/scale`,
      { target_batch_size: targetBatchSize, base },
      { toastOnError: false }
    )
    const saved = response.data.value
    if (response.error.value || !saved) {
      return { batch: null, error: response.error.value || tx('The batch was not scaled.') }
    }
    adoptSaved(id, saved)
    return { batch: saved, error: null }
  }

  /**
   * The save behind the three below. `loaded` is the batch as the form was
   * filled from it: then only what the brewer changed is sent (#235), and
   * `elsewhere` names the fields that another device changed too. Those are
   * not written; `data` has the value they have now.
   */
  async function saveFields(id: string, payload: object, loaded?: object) {
    const body = loaded ? changesFrom(loaded, payload) : payload
    if (!body) return { data: shallowRef(currentBatch.value), error: ref<string | null>(null), elsewhere: [] }
    const response = await api.put<Batch>(`/batches/${id}`, body, {
      toastOnError: false,
    })

    const saved = response.data.value
    if (saved) showSaved(id, saved)

    return {
      data: response.data,
      error: response.error,
      elsewhere: loaded && saved ? changedElsewhere(body, saved) : [],
    }
  }

  /**
   * Save the conditioning record.
   *
   * A plain field `PUT`, not a named endpoint like packaging's: nothing here
   * is coupled to the status, so there is no half-applied state to prevent
   * (design note 4.3). The server does keep the `keg_day` milestone task in
   * step with `planned_packaging_date`, which is why the caller refetches the
   * task list and not only the batch.
   *
   * `toastOnError: false` and the shared `batches:error` left alone, for the
   * same two reasons `packageBatch` does it: the sheet shows the refusal next
   * to the input that caused it, and the batch page renders a full-screen
   * "Error Loading Batch" card for any value of that shared state -- a refused
   * write is not a failed load (the lesson from #399).
   */
  const updateConditioning = (id: string, payload: BatchConditioningPayload, loaded?: object) =>
    saveFields(id, payload, loaded)

  /**
   * Save the brew-day volumes (#457). `toastOnError: false` like the two
   * above: the sheet shows the server's sentence in its own action bar.
   */
  const updateBrewVolumes = (id: string, payload: BatchBrewVolumesPayload, loaded?: object) =>
    saveFields(id, payload, loaded)

  /**
   * Save the carbonation guide's target volumes and keg temperature
   * (conditioning page). The same two columns the packaging record writes, so
   * the packaging sheet pre-fills from what was saved here. Also the Setup
   * view's "CO2 in the beer at packaging". `toastOnError: false`: the page
   * shows the server's sentence under its Save button.
   */
  const updateCarbonationPlan = (
    id: string,
    payload: BatchCarbonationPlanPayload | BatchPackagedCo2Payload,
    loaded?: object
  ) => saveFields(id, payload, loaded)

  /**
   * Record a packaging run: the only way a batch reaches `packaging`.
   *
   * One request rather than a field save plus a status call, because the two
   * are coupled -- a packaging date with no status, or a status with no date,
   * is a record that cannot be read back (design note 4.3). The server writes
   * the fields, validates `conditioning -> packaging`, logs the history row
   * and points the `keg_day` and `ready` milestone tasks at the new dates, in
   * one transaction.
   *
   * `toastOnError: false`: the sheet stays open and shows the refusal next to
   * the inputs that caused it, so a toast on top would say it twice. The
   * shared `batches:error` state is deliberately left alone -- the batch page
   * renders a full-screen "Error Loading Batch" card for any value of it, and
   * a refused write is not a failed load (the lesson from #399).
   */
  async function packageBatch(id: string, payload: BatchPackagePayload) {
    const response = await api.post<BatchPackageResult>(
      `/batches/${id}/package`,
      payload,
      { toastOnError: false }
    )

    if (response.data.value) showSaved(id, response.data.value.batch)

    return { data: response.data, error: response.error }
  }

  /**
   * The day offsets for suggesting a ready-to-drink date.
   *
   * Read from the backend rather than hardcoded in the sheet, so there is one
   * definition of "forced is ready in a week, priming needs a fortnight". The
   * suggestion is pre-filled into an editable field -- never written behind
   * the brewer's back, which is the bug the calendar had (design note 4.2).
   */
  async function fetchPackageDefaults(): Promise<PackageDefaults | null> {
    const response = await api.get<PackageDefaults>('/batches/package-defaults')
    return response.data.value
  }

  /**
   * Get workflow history for a batch.
   *
   * Leaves the shared `loading` and `error` alone (#538). They are the batch
   * page's own: `loading` swaps the whole page for a spinner, so setting it
   * here, after the batch had loaded, unmounted the phase on screen and
   * mounted it again -- and the fermentation phase fetched its tracker data and
   * its plan a second time on every load. The caller has the response.
   */
  async function fetchWorkflowHistory(id: string) {
    return await api.get<WorkflowHistoryEntry[]>(`/batches/${id}/workflow`)
  }

  /**
   * Get valid status transitions for a batch. Leaves `loading` and `error`
   * alone, as `fetchWorkflowHistory` does.
   */
  async function fetchValidTransitions(id: string) {
    return await api.get<ValidTransitions>(`/batches/${id}/status/transitions`)
  }

  return {
    updateConditioning,
    updateCarbonationPlan,
    updateBrewVolumes,
    saveIngredientAmount,
    scale,
    packageBatch,
    fetchPackageDefaults,
    fetchWorkflowHistory,
    fetchValidTransitions,
  }
}
