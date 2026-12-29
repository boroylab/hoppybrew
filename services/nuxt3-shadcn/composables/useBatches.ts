/**
 * Batch management composable
 * Handles brewing batch lifecycle and fermentation tracking
 */

// The phase saves, the tasks and schedule, and the writes that bypass the
// shared cache live in `composables/batches/` (#66). This module holds the
// shared state and the batch list's own requests, puts the rest together and
// re-exports every name it always exported, so callers and Nuxt's
// auto-imports are unchanged.

import { calendarDay } from '@/composables/calendarDay'
import type { Batch, BatchCreate, BatchSaveResult, BatchStatus, BatchStatusUpdate, BatchUpdate } from './batches/types'
import { batchPhaseSaves } from './batches/phaseSaves'
import { batchTaskRequests } from './batches/tasks'
import { batchDirectWrites } from './batches/directWrites'
import { maySendAgain } from '@/composables/useApi'
import { changedAt } from '@/lib/changes'
import { tx } from '@/lib/translate'
import { useLatestRequest } from '@/composables/useLatestRequest'

export type {
  BatchTask,
  BatchTaskCreate,
  BatchTaskUpdate,
  BatchDay,
  BatchPhase,
  BatchDates,
  BatchStatus,
  Batch,
  BatchUpdate,
  BatchCreate,
  BatchStatusUpdate,
  BatchIngredientKind,
  BatchSaveResult,
  BatchConditioningPayload,
  BatchCarbonationPlanPayload,
  BatchBrewVolumesPayload,
  BatchKeg,
  BatchKegPayload,
  BatchPackagePayload,
  BatchPackageResult,
  PackageDefaults,
  WorkflowHistoryEntry,
  ValidTransitions,
  BatchReading,
  BatchScheduleItem,
} from './batches/types'

/** `currentBatch` is one for the whole app, and so is the order its answers count in. */
const openedLast = useLatestRequest()

export const useBatches = () => {
  const api = useApi()
  const { buildUrl } = useApiConfig()

  // Shared, SSR-safe state (keyed via Nuxt's useState) so every useBatches()
  // call returns the same reactive instances. See FRONTEND_ARCHITECTURE.md.
  const batches = useState<Batch[]>('batches', () => [])
  const currentBatch = useState<Batch | null>('batches:current', () => null)
  const loading = useState('batches:loading', () => false)
  const error = useState<string | null>('batches:error', () => null)

  /**
   * Fetch all batches from backend
   */
  async function fetchAll() {
    loading.value = true
    error.value = null

    const response = await api.get<Batch[]>('/batches')

    if (response.error.value) {
      error.value = response.error.value
    } else {
      batches.value = response.data.value || []
    }

    loading.value = false
    return { data: batches, loading, error }
  }

  /**
   * Fetch single batch by ID, to open its page. The answer for a batch that was
   * left for another one meanwhile changes nothing (#353): the page went back
   * to its spinner, and what was typed on it was gone.
   */
  async function fetchOne(id: string) {
    loading.value = true
    error.value = null

    const { value: response, latest } = await openedLast.run(() => api.get<Batch>(`/batches/${id}`))
    if (!latest) return { data: currentBatch, loading, error }

    if (response.error.value) {
      error.value = response.error.value
    } else {
      currentBatch.value = response.data.value
    }

    loading.value = false
    return { data: currentBatch, loading, error }
  }

  /**
   * Create new batch from recipe
   */
  async function create(batchData: BatchCreate) {
    loading.value = true
    error.value = null

    const response = await api.post<Batch>('/batches', batchData)

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { data: null, error }
    }

    if (response.data.value) {
      batches.value.push(response.data.value)
    }

    loading.value = false
    return { data: response.data, error }
  }

  /**
   * Fetch the batch on the page again, quietly (#628).
   *
   * `fetchOne` sets the shared `loading` and `error`, and the batch page swaps
   * everything for a spinner while `loading` is true -- which unmounted every
   * phase, the planning card's half-typed boxes and any open dialog with them
   * (#636). This is for a batch that is already on screen: the page stays as
   * it is while the request runs and takes the answer when it arrives. A
   * failed reload keeps what is shown; `useApi` toasts why.
   *
   * `onlyNewer` is for a page that looks by itself what another device did: an
   * answer that has nothing new, or was overtaken by a save, changes nothing.
   */
  async function reloadOne(id: string | number, { onlyNewer = false } = {}): Promise<boolean> {
    const response = await api.get<Batch>(`/batches/${id}`)
    const fresh = response.data.value
    if (response.error.value || !fresh) return false
    const shown = currentBatch.value
    const isNewer = String(shown?.id) !== String(id) || changedAt(fresh) > changedAt(shown)
    if (!onlyNewer || isNewer) adoptSaved(id, fresh)
    return true
  }

  /**
   * Save batch details (`PUT /batches/{id}`).
   *
   * Leaves the shared `loading` and `error` alone, like the planning card's
   * other saves (#628): `loading` swapped the whole batch page for a spinner
   * on every save of a name, a note or a profile, remounting the planning
   * card, and a refusal left `error` set, which the page rendered as a failed
   * load ("Error Loading Batch") over a batch that was still there. `useApi`
   * toasts the server's reason; the caller gets it too.
   */
  async function update(id: string | number, batchData: BatchUpdate): Promise<BatchSaveResult> {
    const response = await api.put<Batch>(`/batches/${id}`, batchData)
    const saved = response.data.value
    if (response.error.value || !saved) {
      return { batch: null, error: response.error.value || tx('The batch was not saved.') }
    }
    adoptSaved(id, saved)
    return { batch: saved, error: null }
  }

  /**
   * Update batch status (workflow progression)
   *
   * `toastOnError: false` because the caller renders the refusal itself: the
   * batch detail page raises a toast from `error.value`. Left on, `useApi`
   * toasted as well, so a rejected transition arrived twice. The message
   * callers get has already been through `errorMessageFrom`, so it is the
   * server's own sentence -- "Invalid status transition from planning to
   * complete. Valid transitions: ..." -- not `[object Object]`.
   */
  async function updateStatus(id: string, statusUpdate: BatchStatusUpdate) {
    loading.value = true
    error.value = null

    // `today` is the brewer's calendar day (#604). The server's clock is UTC,
    // so for the first hour or two after local midnight east of UTC its "today"
    // is still yesterday -- and that is the day a batch entering conditioning
    // was dated with.
    let unanswered = false
    const response = await api.put<Batch>(
      `/batches/${id}/status`,
      { ...statusUpdate, today: calendarDay(new Date()) },
      { toastOnError: false, onError: (e) => { unanswered = maySendAgain(e) } }
    )

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      // Nobody said no: the batch may have moved all the same (#428).
      return { data: null, error, unanswered }
    }

    if (response.data.value) {
      showSaved(id, response.data.value)
    }

    loading.value = false
    return { data: response.data, error }
  }

  /** The API numbers its batches and the address is text: 7 and '7' are one batch. */
  const sameBatch = (batch: Batch, id: string | number) => String(batch.id) === String(id)

  /**
   * Show what a planning-card save answered with, if that batch is still the
   * one on the page. The answer can arrive after the brewer has opened
   * another batch, and must not replace it.
   */
  function adoptSaved(id: string | number, saved: Batch) {
    const index = batches.value.findIndex((b) => sameBatch(b, id))
    if (index !== -1) batches.value[index] = saved
    if (currentBatch.value && sameBatch(currentBatch.value, id)) {
      currentBatch.value = saved
    }
  }

  /** The same for a save of the batch page's own, which opens the batch when none is. */
  function showSaved(id: string | number, saved: Batch) {
    if (!currentBatch.value) currentBatch.value = saved
    adoptSaved(id, saved)
  }

  /**
   * Delete batch, and put what was taken from stock for it back or leave it used
   */
  async function remove(id: string, returnStock = false) {
    loading.value = true
    error.value = null

    const response = await api.delete(`/batches/${id}${returnStock ? '?return_stock=true' : ''}`)

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { success: false, error }
    }

    batches.value = batches.value.filter((b) => !sameBatch(b, id))
    if (currentBatch.value && sameBatch(currentBatch.value, id)) {
      currentBatch.value = null
    }

    loading.value = false
    return { success: true, error: null }
  }

  /**
   * Get active batches (in fermentation/conditioning)
   */
  function getActiveBatches() {
    return batches.value.filter((b) =>
      ['brewing', 'fermenting', 'conditioning'].includes(b.status)
    )
  }

  /**
   * Get batches by status
   */
  function getBatchesByStatus(status: BatchStatus) {
    return batches.value.filter((b) => b.status === status)
  }

  const { createBatchFromForm, saveBatchChanges, sendIngredientAmount } = batchDirectWrites(buildUrl)

  const {
    updateConditioning,
    updateCarbonationPlan,
    updateBrewVolumes,
    saveIngredientAmount,
    scale,
    packageBatch,
    fetchPackageDefaults,
    fetchWorkflowHistory,
    fetchValidTransitions,
  } = batchPhaseSaves({ api, currentBatch, adoptSaved, showSaved, sendIngredientAmount })

  const {
    fetchTasks,
    fetchBatchDates,
    createTask,
    updateTask,
    deleteTask,
    reorderTasks,
    fetchSchedule,
    saveSchedule,
  } = batchTaskRequests(api)

  // Force a refetch of the shared list (e.g. after a mutation elsewhere).
  const refresh = () => fetchAll()

  return {
    batches,
    currentBatch,
    loading,
    error,
    refresh,
    fetchAll,
    fetchOne,
    reloadOne,
    create,
    update,
    updateStatus,
    updateConditioning,
    updateCarbonationPlan,
    updateBrewVolumes,
    saveIngredientAmount,
    scale,
    packageBatch,
    fetchPackageDefaults,
    fetchWorkflowHistory,
    fetchValidTransitions,
    remove,
    getActiveBatches,
    getBatchesByStatus,
    fetchTasks,
    fetchBatchDates,
    createTask,
    updateTask,
    deleteTask,
    reorderTasks,
    fetchSchedule,
    saveSchedule,
    createBatchFromForm,
    saveBatchChanges,
    sendIngredientAmount,
    adoptSaved,
  }
}
