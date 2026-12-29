/**
 * The planning phase's own state, the part above the ingredient rows: the
 * notes box, the saves and the size, the brewhouse, the mash and fermentation
 * profiles, and the info row. Moved out of BatchPlanningPhase.vue (#66) in
 * the order it ran there, so the composables are called, and their watchers
 * registered, as before. `usePlanningPhaseIngredients` takes it from here.
 */
import { computed, nextTick, onActivated, onBeforeUnmount, onDeactivated } from 'vue'
import { batchInfoUpdates, useBatchInfoForm } from '@/composables/batchInfoForm'
import { useBatchScaling } from '@/composables/useBatchScaling'
import { createSaveQueue } from '@/composables/saveQueue'
import { useBatches } from '@/composables/useBatches'
import { useBatchOutbox } from '@/composables/useBatchOutbox'
import type { Batch, BatchUpdate } from '@/composables/useBatches'
import type { PlanningBase } from '@/composables/batches/types'
import { changesFrom } from '@/lib/changes'
import { askBeforeLeaving } from '@/lib/unsavedForms'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useToast } from '@/composables/useToast'
import { whenConnected } from '@/lib/whenConnected'
import { useBatchMashProfile } from '@/composables/useBatchMashProfile'
import { useBatchFermentationProfile } from '@/composables/useBatchFermentationProfile'
import { useEquipment } from '@/composables/useEquipment'
import { tx } from '@/lib/translate'

/**
 * The batch, and three older spellings the card still falls back to. The
 * API's `Batch` sends none of them (its boil time is `recipe.boil_time`, its
 * style `recipe.style_name`, its colour `recipe.est_color`), so they read
 * `undefined` and the fallback after them wins (#239).
 */
export type PlanningBatch = Batch & {
  boil_time?: number
  recipe?: (Batch['recipe'] & { style?: string; srm?: number }) | null
}

export interface PlanningPhaseProps {
  batch: PlanningBatch
  /** Bumped by the page when the batch took from stock or put back. */
  stockRevision?: number
}

/** The phase's `update-batch` event: the fields to save on the batch. */
export type PlanningPhaseEmit = (event: 'update-batch', data: BatchUpdate) => void

export function usePlanningPhaseBasics(props: PlanningPhaseProps, emit: PlanningPhaseEmit) {
  // Inventory ledger for shopping list integration
  const inventoryLedger = useInventoryLedger()

  // The batch's notes (#403, T8).
  //
  // Until `0069` there was no column and no `notes` field on `BatchUpdate`, so
  // `props.batch.notes` was always undefined and the box was always empty on
  // load, however many notes had been "saved" into it.
  //
  // The rules the box follows -- track the prop without eating an unsaved edit,
  // trim, send null for empty, write nothing when nothing changed -- live in
  // `useBatchNotesBox` so they can be tested without mounting this file.
  const { text: batchNotes, theirs: otherNotes, unsent: notesUnsent, flush: updateNotes, keep: keepNotes } = useBatchNotesBox(
    computed(() => props.batch),
    async (notes, before) => {
      if (!canEdit()) return null
      const batchId = props.batch.id
      return (await saveInOrder(() => updateBatch(batchId, { notes: notes as string, base: { notes: before } }))).batch
    }
  )
  // The other device's note is shown, or the server did not take this one:
  // what is typed is on the page only.
  askBeforeLeaving(() => otherNotes.value !== null || notesUnsent.value)

  const { buildUrl } = useApiConfig()
  const { listEquipment } = useEquipment()

  // What the planning card saves on the batch's own ingredient rows (#604): an
  // amount when its box is left, and every amount with the size when the batch
  // is scaled. Both go through `useBatches`, which leaves the page-wide spinner
  // alone, and through one queue, so they reach the server in the order they
  // were made. A viewer's boxes are disabled; the API refuses a viewer's write.
  const { saveIngredientAmount, scale: scaleBatch, update: updateBatch, reloadOne } = useBatches()
  const { send: sendKept } = useBatchOutbox()
  const { readOnly } = useCurrentUser()
  const toast = useToast()
  const saveInOrder = createSaveQueue()
  const canEdit = () => !readOnly.value

  // What another device planned meanwhile (#307), as on brew day. Not while
  // another phase is in view: that one looks for itself where it matters.
  let inView = true
  const lookForNewer = () => reloadOne(props.batch.id, { onlyNewer: true })
  const stopLooking = whenConnected(() => {
    if (!inView) return
    if (notesUnsent.value) updateNotes()
    // A profile chosen without a connection has its name and no steps yet.
    if (selectedMashProfileId.value && !mashSteps.value.length) refreshMashProfiles()
    if (selectedFermentationProfileId.value && !fermentationStepsView.value.length) refreshFermentationProfiles()
    lookForNewer()
  })
  onActivated(() => { inView = true })
  // The brew day was started elsewhere, or the page is left: the box may never
  // get its blur.
  onDeactivated(() => { inView = false; updateNotes() })
  onBeforeUnmount(() => { stopLooking(); updateNotes() })

  /** After a refusal: whether the batch is something else by now, once the page shows it. */
  async function changedSince(base: PlanningBase): Promise<boolean> {
    await lookForNewer()
    await nextTick()
    return base.status !== props.batch.status || base.batch_size !== props.batch.batch_size
  }

  /** Tells the ingredient rows, which are made later, that this page scaled the batch. */
  const rows: { scaledHere?: (saved: Batch) => void } = {}

  // The target size, in `useBatchScaling` so its rules can be tested without
  // mounting this file. The saved size is the batch's own: there is no second
  // "original" size kept here, which is what let the page show scaled amounts
  // that were never saved.
  const { targetBatchSize, scaleFactor, scaling, applyScaling, resetScaling } =
    useBatchScaling(
      computed(() => props.batch),
      {
        scale: (size) => {
          const batchId = props.batch.id
          const { status, batch_size } = props.batch
          return saveInOrder(async () => {
            // An amount kept for later was typed at the size before.
            await sendKept(batchId)
            const { batch, error } = await scaleBatch(batchId, size, { status, batch_size })
            if (batch) rows.scaledHere?.(batch)
            else await changedSince({ status, batch_size })
            return error ? tx('The batch was not scaled: {0}', [error]) : null
          })
        },
        // A batch with no size has nothing to scale from: the size alone.
        setSize: (size) => emit('update-batch', { batch_size: size }),
        canEdit,
        toast,
      }
    )

  // Which brewhouse this batch is planned on.
  //
  // `GET /equipment` sends `id` as a number and this file compared it against
  // `String(props.batch.equipment_id)`, so a saved selection never matched on the
  // next load: the card said "No equipment selected" over a batch that had
  // equipment, and the water and boil figures fell back to defaults. The rules --
  // normalise ids at the boundary, re-derive the selection whenever the batch or
  // the list changes, write `equipment_id` as a number -- live in
  // `useBatchEquipmentSelection` so they can be tested without mounting this file.
  const {
    dialogOpen: equipmentDialogOpen,
    profiles: equipmentProfiles,
    loading: loadingEquipment,
    problem: equipmentProblem,
    missing: equipmentMissing,
    selected: selectedEquipment,
    selectedId: selectedEquipmentId,
    select: selectEquipment,
    confirm: confirmEquipmentSelection,
    refresh: fetchEquipmentProfiles,
  } = useBatchEquipmentSelection(
    computed(() => props.batch),
    (payload) => emit('update-batch', payload),
    () => listEquipment()
  )

  // Mash and fermentation profiles (#25, #99). The lists, the selection and the
  // step maths live in their composables (#66); this file still loads them and
  // restores the selection from `onMounted`, in the same order as before.
  const {
    mashProfiles,
    loadingMashProfiles,
    selectedMashProfileId,
    mashSteps,
    mashChartSteps,
    totalMashTime,
    fetchMashProfiles,
    handleMashProfileSelection,
    refreshMashProfiles,
    restoreMashSelection,
  } = useBatchMashProfile(
    computed(() => props.batch),
    (payload) => emit('update-batch', payload),
    buildUrl,
    () => selectedEquipment.value?.heat_profile?.ramps ?? {}
  )

  const {
    fermentationProfiles,
    loadingFermentationProfiles,
    selectedFermentationProfileId,
    fermentationStepsView,
    fermentationChartSteps,
    fermentationIsPressurized,
    fermentationTotalDays,
    fetchFermentationProfiles,
    handleFermentationProfileSelection,
    refreshFermentationProfiles,
    restoreFermentationSelection,
  } = useBatchFermentationProfile(
    computed(() => props.batch),
    (payload) => emit('update-batch', payload),
    buildUrl
  )

  // The recipe this batch was made from, for the read-only Recipe row (#403,
  // T8). `batch.recipe` is the frozen `is_batch` copy, which carries the
  // original's name -- so this needs no extra request, where the dropdown it
  // replaces fetched every recipe in the database to populate itself.
  const recipeName = computed<string>(() => props.batch?.recipe?.name || '')

  // Batch info - always editable in planning phase
  //
  // `recipe_id` is gone from here (#403, T8). It was in the form, the watcher
  // and the saved payload, and `BatchUpdate` has never declared it -- so it rode
  // along on every blur and was dropped by pydantic every time. The Recipe row
  // above now reads rather than writes; see the comment there for why
  // re-pointing a batch at another recipe is not a thing this endpoint should
  // accept. Each box follows its own saved value, so the answer to one box's
  // save leaves the next box's typing alone (#628); see `useBatchInfoForm`.
  const editForm = useBatchInfoForm(computed(() => props.batch))

  function saveInfo() {
    // Name, number and brewer only. This row has no brew-date input, and it used
    // to echo the date back on every blur after converting it to the UTC day --
    // which, for a brew date stored as local midnight, is the day before. Each
    // save of the name moved the brew date one day earlier.
    // Only the boxes that were changed: the others may be newer on another device.
    const changed = changesFrom(props.batch, batchInfoUpdates(editForm.value))
    if (!changed) return
    const { base: _, ...fields } = changed
    emit('update-batch', fields)
  }

  return {
    inventoryLedger, batchNotes, otherNotes, updateNotes, keepNotes, buildUrl, changedSince, rows, saveIngredientAmount, readOnly, toast,
    saveInOrder, canEdit,
    targetBatchSize, scaleFactor, scaling, applyScaling, resetScaling,
    equipmentDialogOpen, equipmentProfiles, loadingEquipment, equipmentProblem, equipmentMissing, selectedEquipment,
    selectedEquipmentId, selectEquipment, confirmEquipmentSelection, fetchEquipmentProfiles,
    mashProfiles, loadingMashProfiles, selectedMashProfileId, mashSteps, mashChartSteps,
    totalMashTime, fetchMashProfiles, handleMashProfileSelection, refreshMashProfiles,
    restoreMashSelection,
    fermentationProfiles, loadingFermentationProfiles, selectedFermentationProfileId,
    fermentationStepsView, fermentationChartSteps, fermentationIsPressurized,
    fermentationTotalDays, fetchFermentationProfiles, handleFermentationProfileSelection,
    refreshFermentationProfiles, restoreFermentationSelection,
    recipeName, editForm, saveInfo,
  }
}
