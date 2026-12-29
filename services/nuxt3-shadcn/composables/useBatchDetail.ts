/**
 * State and actions of the batch page (pages/batches/[id]/index.vue): the
 * batch, which phase is being viewed, the status history, the phase
 * transitions, the edit dialog, the header menu's note, Delete and Duplicate,
 * and the task list (useBatchTasks).
 *
 * Everything lives on the page, so nothing is lost when a kept-alive phase is
 * switched away from. Extracted from pages/batches/[id]/index.vue (#66).
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { ConfirmRequest } from '@/components/ConfirmDialog.vue'
import { tasksFollowingBrewDay } from '~/composables/batchSchedule'
import { calendarDay } from '~/composables/calendarDay'
import { useBatchAnnotationsApi, type AnnotationPayload } from '~/composables/batchAnnotations'
import { sheetIsOpen } from '~/composables/openSheets'
import { useBatchStock } from '~/composables/useBatchStock'
import { useApi } from '~/composables/useApi'
import type { PackagingCheck } from '~/composables/usePackagingCheck'
import { useBatchOutbox } from '~/composables/useBatchOutbox'
import { useBatchTasks } from '~/composables/useBatchTasks'
import type { Batch, BatchStatus, BatchUpdate, WorkflowHistoryEntry } from '~/composables/useBatches'
import { phaseOfStatus } from '~/composables/useBatchPhase'
import { formatDate } from '@/lib/dates'
import { isPlannedChoice, plannedBefore, withPlanned } from '@/lib/plannedChoices'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'
import { fromServer } from '@/lib/translateServer'

/** The id of the Brew Schedule card, which the header's "Schedule" scrolls to. */
export const BREW_SCHEDULE_ID = 'batch-brew-schedule'

/** `ask` puts a question in the page's own ConfirmDialog. */
export function useBatchDetail(options: { ask?: (question: ConfirmRequest) => Promise<boolean> } = {}) {
  const route = useRoute()
  const router = useRouter()
  const { fetchOne, reloadOne, currentBatch, error, update: updateBatch, scale: scaleBatch,
          updateStatus, fetchTasks, createTask, updateTask, deleteTask,
          fetchWorkflowHistory } = useBatches()
  const { post } = useApi()
  const outbox = useBatchOutbox()
  const toast = useToast()
  const { canWrite, readOnly } = useCurrentUser()

  const batchId = route.params.id as string

  /**
   * The batch this page is for, once it has loaded (#628).
   *
   * `currentBatch` is shared state: on arriving from another batch it still
   * holds that one until this page's request answers. The page renders from
   * this instead, and only this decides between the batch, the error card and
   * the spinner -- not the shared `loading`, which every write used to set
   * and which swapped the whole page (and the open dialog, #636) for a
   * spinner on each save.
   *
   * With what was chosen for it here and is not on the server yet (#352).
   */
  const batch = computed(() =>
    currentBatch.value && String(currentBatch.value.id) === String(batchId)
      ? withPlanned(currentBatch.value, outbox.unsaved(batchId))
      : null
  )
  // A refusal left over from another page is not this batch's.
  if (!batch.value) error.value = null

  // Which phase the user is *viewing* (UI only), distinct from the batch's actual
  // brew status. Clicking a phase icon changes this — no API call, no state change.
  // It follows the real status on load and after an explicit transition.
  const viewingPhase = ref<BatchStatus | null>(null)
  // Under an open sheet it waits: see `openSheets.ts`.
  let followed: string | undefined
  watch(
    [() => batch.value?.status, sheetIsOpen] as const,
    ([status, sheetOpen]) => {
      if (!status || status === followed || (followed && sheetOpen)) return
      followed = status
      // A legacy `packaging` batch is shown as conditioning (2.3.0).
      viewingPhase.value = phaseOfStatus(status as BatchStatus)
    },
    { immediate: true }
  )

  /**
   * The batch's status history.
   *
   * Loaded here because it is the only record of when the fermentation,
   * complete and archived phases started -- none of the three has a date column,
   * and this task deliberately adds none: a `completed_date` would have been
   * NULL on every batch finished before it existed, with nothing honest to backfill it
   * from. `composables/useBatchPhase.ts` is what reads it.
   */
  const history = ref<WorkflowHistoryEntry[]>([])

  async function loadHistory() {
    const response = await fetchWorkflowHistory(batchId)
    history.value = response.data.value ?? []
    // A failed *history* fetch is not a failed batch load. This page renders a
    // full-screen "Error Loading Batch" card for any non-null value of the
    // shared `error` state, and losing the whole batch page because a day
    // counter could not be worked out is the same mistake #399 fixed for a
    // refused transition.
    if (response.error.value && batch.value) error.value = null
  }

  /** True while the archive transition is in flight, so the button can wait. */
  const archiving = ref(false)

  // Dialog states
  const showEditDialog    = ref(false)

  const taskList = useBatchTasks({
    batchId,
    brewDate: () => batch.value?.brew_date,
    hops: () => batch.value?.inventory_hops,
    beverageType: () => batch.value?.beverage_type,
    fetchTasks,
    createTask,
    updateTask,
    deleteTask,
    // Brew Day moved the brew date: the same question as when that is edited.
    onDayChanged: async () => {
      const before = batch.value?.brew_date
      await fetchBatch()
      if (calendarDay(before) !== calendarDay(batch.value?.brew_date)) await offerTaskMove(before)
    },
  })
  const { loadTasks, moveTasks, tasks } = taskList

  /**
   * After the brew date changed from `before`: offer to move the open tasks
   * that were counted from it (#240). Nothing to move, nothing asked.
   */
  const offerTaskMove = async (before: string | undefined) => {
    const shown = batch.value
    if (!shown) return
    const moves = tasksFollowingBrewDay(tasks.value, before, shown.brew_date, shown)
    if (!moves.length) return
    const sure = await options.ask?.({
      title: tx('Move the open tasks too?'),
      description: tx(
        'The brew date is now {0}, it was {1}. Planned from the old date: {2}. Tasks that are done, or that you dated yourself, stay.',
        [formatDate(shown.brew_date), formatDate(before), plural(moves.length, 'open task')]
      ),
      confirmLabel: tx('Move the tasks'),
      cancelLabel: tx('Leave them'),
      destructive: false,
    })
    if (sure) await moveTasks(moves)
  }

  /**
   * Load the batch, or fetch it again after a change made elsewhere.
   *
   * Once the batch is on screen this is a quiet reload (`reloadOne`): the page
   * stays as it is and takes the answer when it comes. Only the first load,
   * and "Try Again" after a failed one, go through `fetchOne` and its error.
   */
  const fetchBatch = async () => {
    if (!batchId) return
    if (batch.value) await reloadOne(batchId)
    else await fetchOne(batchId)
  }

  // View a phase without mutating the real brew state (no API call). Used by the
  // timeline / header phase icons so the user can freely review any phase.
  const handleViewPhase = (newPhase: BatchStatus) => {
    viewingPhase.value = newPhase
  }

  // Phase transition handlers - change the ACTUAL brew state (explicit actions
  // only, e.g. "Start Brew Day"); still governed by the backend state machine.
  // Resolves whether the batch moved.
  let moving = false
  const handlePhaseChange = async (newPhase: BatchStatus): Promise<boolean> => {
    // A second tap while the batch moves was refused by the server, and looked
    // as if the move had failed.
    if (moving) return false
    moving = true
    try {
      return await movePhase(newPhase)
    } finally {
      moving = false
    }
  }

  /** The phase that was asked for and not answered: the server may have it (#428). */
  let unheard: BatchStatus | null = null

  const movePhase = async (newPhase: BatchStatus): Promise<boolean> => {
    if (!batch.value) return false

    const currentStatus = batch.value.status

    // Don't process if clicking current status, unless the page found out by
    // itself that the last press did it.
    if (currentStatus === newPhase) {
      const moved = unheard === newPhase
      unheard = null
      return moved
    }

    // Brewing starts today: a batch planned for another day takes today as its
    // brew date (#240). The server leaves one that was brewed before alone.
    const today = calendarDay(new Date())!
    const otherDay =
      currentStatus === 'planning' && newPhase === 'brewing' && calendarDay(batch.value.brew_date) !== today

    // The brew day starts from the plan as it is here.
    await outbox.send(batchId)
    const result = await updateStatus(String(batch.value.id), {
      status: newPhase,
      from_status: currentStatus,
      ...(otherDay ? { brew_date: today } : {}),
    })

    // `result.error` is the composable's Ref, which is a truthy object on every
    // call -- so the old `if (result.error)` took the failure branch even when
    // the transition succeeded, and `fetchBatch()` below had never once run. The
    // page kept showing the old phase until something else refetched it, while
    // the console claimed every successful change had failed. Read `.value`.
    const message = result.error.value
    unheard = message ? (result.unanswered ? newPhase : unheard) : null
    if (message) {
      // `error` is the shared `batches:error` state, and this page renders a
      // full-screen "Error Loading Batch" card for any non-null value of it. A
      // refused *write* is not a failed *load*: left set, a 400 on a transition
      // replaced the whole batch page with an error card and a "Try Again"
      // button, which is not what went wrong and not what to do about it.
      // Clear it, and let the toast carry the message.
      error.value = null
      // It may be in another phase by now (#402): show the batch as it is.
      await fetchBatch()
      const nowIn = batch.value?.status
      if (nowIn !== currentStatus) await loadHistory()
      // Only the answer was lost, now or at the press before this one: it has
      // moved, and what comes with the move is still to be done (#428).
      if (nowIn === newPhase && unheard === newPhase) {
        unheard = null
        return true
      }
      // The server explains which transitions are actually valid from here;
      // `useApi` has already unwrapped that sentence through `errorMessageFrom`,
      // so show it rather than dropping it into the console (#399).
      toast.error(message, { title: tx('Could not change phase') })
      return false
    }

    await fetchBatch() // Refresh to show updated state
    // The transition just wrote a `batch_workflow_history` row, and that row is
    // what dates the phase the batch has moved into -- so the day counters and
    // the phase pips are stale until this runs.
    await loadHistory()
    return true
  }

  /**
   * After Start Brew Day on another day than `before`, the planned one: offer
   * the tasks, and say that the brew date is today now, with the way back.
   */
  const tellNewBrewDate = async (before: string | undefined) => {
    const now = batch.value?.brew_date
    if (!before || !now || calendarDay(before) === calendarDay(now)) return
    // The question first: while it is open the message cannot be pressed.
    await offerTaskMove(before)
    toast.info(tx('The brew date is now {0}, it was {1}.', [formatDate(now), formatDate(before)]), {
      duration: 15000,
      action: {
        label: tx('Keep {0}', [formatDate(before)]),
        run: async () => {
          if (await handleBatchUpdate({ brew_date: before })) await offerTaskMove(now)
        },
      },
    })
  }

  /** What this batch takes out of stock, on Start Brew Day or from the menu. */
  const stock = useBatchStock(batchId)
  let startingBrewDay = false

  /**
   * Start Brew Day: first the list of what comes out of stock, whose button is
   * `confirmStock`; straight on when there is nothing to take. Stock never
   * stops the brew: a list that cannot be read is said afterwards.
   */
  const startBrewDay = async () => {
    if (startingBrewDay) return
    startingBrewDay = true
    try {
      const offered = await stock.offer()
      if (offered === 'list') return
      const planned = batch.value?.brew_date
      const started = await handlePhaseChange('brewing')
      if (started && offered === 'failed') {
        stock.notTaken(tx('The brew day has started, but your stock could not be read, so nothing was taken from it.'))
      }
      if (started) await tellNewBrewDate(planned)
    } finally {
      startingBrewDay = false
    }
  }

  /** The stock list's button: start the brew day and take, or only take. */
  const confirmStock = async () => {
    if (stock.mode.value === 'menu') return await stock.takeNow()
    if (stock.busy.value) return
    // As ticked now: the page is read again before anything is taken.
    const lines = stock.toTake.value
    const changes = stock.changes.value.filter((row) => row.take)
    stock.busy.value = true
    try {
      const planned = batch.value?.brew_date
      // The brew first. If that is refused, nothing leaves the stock.
      const started = await handlePhaseChange('brewing')
      // Not known yet whether it has started: the list stays, to press again.
      if (!started && unheard) return
      stock.open.value = false
      if (started) {
        await stock.take(lines, true)
        await stock.takeChanges(changes)
        tellNewBrewDate(planned)
      }
    } finally {
      stock.busy.value = false
    }
  }

  const startFermentation = async () => {
    await handlePhaseChange('fermenting')
  }

  /**
   * Whether to move into conditioning although fermentation may not be over:
   * the packaging sheet's own warning, or that no gravity is recorded at all.
   * A check that cannot be asked never holds up the move.
   */
  const sureItHasFinished = async () => {
    const { data } = await post<PackagingCheck>(`/batches/${batchId}/packaging-check`, {}, {
      toastOnError: false,
    })
    const doubt = data.value?.fermentation_warning || data.value?.no_gravity_warning
    if (!doubt || !options.ask) return true
    return await options.ask({
      title: tx('Fermentation may not be finished'),
      description: fromServer(doubt),
      confirmLabel: tx('Move it anyway'),
      cancelLabel: tx('Leave it in the fermenter'),
      destructive: false,
    })
  }

  let movingToConditioning = false
  const startConditioning = async () => {
    if (movingToConditioning) return
    movingToConditioning = true
    try {
      if (await sureItHasFinished()) await handlePhaseChange('conditioning')
    } finally {
      movingToConditioning = false
    }
  }

  /**
   * A packaging run was saved by the sheet (T7b2, 2.3.0).
   *
   * There is deliberately no status call here. Kegging or bottling a
   * fermenting batch goes through `POST /batches/{id}/package`, which writes
   * the record, moves it into conditioning and logs the history row in one
   * transaction; on a conditioning batch the same call records how it was
   * packaged without moving it. So the page's job afterwards is to refetch
   * the batch (the phase watcher follows it into its new status), the tasks
   * (`keg_day` moved to the real date) and the history, whose new row dates
   * the phase. It used to be the same function as `handleConditioningSaved`
   * (#637) and left the history, and with it the phase pips, stale.
   */
  const handlePackaged = async () => {
    await fetchBatch()
    await loadTasks()
    await loadHistory()
  }

  /** The conditioning record (or the keg temperature) was saved (T7c). */
  const handleConditioningSaved = async () => {
    await fetchBatch()
  }

  const completeBatch = async () => {
    await handlePhaseChange('complete')
  }

  /** "Go back to fermentation" in the header menu (#247), once the page has asked. */
  const goBack = async (phase: BatchStatus) => {
    await handlePhaseChange(phase)
  }

  /**
   * The confirmed archive (T7d).
   *
   * The confirmation itself lives in the card; by the time this runs the brewer
   * has said yes twice. One validated transition, which writes the history row,
   * and `archived` has no transitions out of it -- so `handlePhaseChange`'s
   * refusal path is what shows the server's sentence if anything goes wrong, and
   * the batch stays `complete` with the button still there.
   */
  const archiveBatch = async () => {
    archiving.value = true
    try {
      await handlePhaseChange('archived')
    } finally {
      archiving.value = false
    }
  }

  /** The tasting record was saved (T7d). */
  const handleTasteSaved = async () => {
    await fetchBatch()
  }

  /**
   * Save fields from a phase or a card (`update-batch`): one `PUT`, whose
   * answer is the batch, so there is nothing to refetch. Returns whether it
   * was saved; a refusal is toasted by `useApi` and the page stays (#628).
   */
  const handleBatchUpdate = async (updatedData: BatchUpdate): Promise<boolean> => {
    const shown = batch.value
    if (!shown) return false
    const { error: refusal } = await updateBatch(shown.id, updatedData)
    return refusal === null
  }

  /**
   * The same for the planning phase, whose choices are kept on this device and
   * sent again until the server has them (#352), as brew day's figures are.
   */
  const handlePlanningUpdate = async (updatedData: BatchUpdate) => {
    const shown = batch.value
    if (!shown) return
    const [choices, others] = [true, false].map((planned) =>
      Object.entries(updatedData).filter(([path]) => isPlannedChoice(path) === planned)
    )
    if (choices.length) {
      outbox.change(batchId, Object.fromEntries(
        choices.map(([path, to]) => [path, { to: to ?? null, ...plannedBefore(shown, path) }])
      ))
      await outbox.send(batchId)
    }
    if (others.length) await handleBatchUpdate(Object.fromEntries(others))
  }

  /** True while Edit Batch Details is saving, so its Save button waits. */
  const editSaving = ref(false)

  /**
   * Save the Edit Batch Details dialog (#636, #628).
   *
   * A new size scales the batch, as "Apply scaling" on the planning card does:
   * the server multiplies every malt, hop and misc amount and saves them with
   * the size. The dialog used to `PUT` the size alone, so the amounts stayed
   * the old size's. A batch with no size has nothing to scale from, and gets
   * the size alone. The rest of the fields follow in one `PUT`.
   *
   * The dialog closes only when everything was saved; on a refusal it stays
   * open with what was typed, and the toast says why.
   */
  const saveEditDialog = async (data: Partial<Batch>) => {
    const shown = batch.value
    if (!shown || editSaving.value) return
    editSaving.value = true
    const before = shown.brew_date
    try {
      const { batch_size: size, ...rest } = data
      const current = Number(shown.batch_size) || 0
      // An emptied or non-positive box keeps the size: there is no batch of
      // nothing, and 0 would leave nothing to scale from next time.
      const typed = Number(size)
      const wanted = typed > 0 ? typed : current
      const fields: Partial<Batch> = { ...rest }
      if (wanted !== current) {
        if (current > 0 && wanted > 0) {
          const { error: refusal } = await scaleBatch(shown.id, wanted, {
            status: shown.status, batch_size: shown.batch_size,
          })
          if (refusal) {
            toast.error(refusal, { title: tx('The batch was not scaled') })
            return
          }
        } else {
          fields.batch_size = wanted
        }
      }
      if (Object.keys(fields).length && !(await handleBatchUpdate(fields))) return
      showEditDialog.value = false
      if (fields.brew_date) offerTaskMove(before)
    } finally {
      editSaving.value = false
    }
  }

  // ── The header menu's "Notes" (#550) ──────────────────────────────────────────
  const notesApi = useBatchAnnotationsApi(() => batchId)
  const noteDialog = ref({ open: false, busy: false, error: null as string | null })
  /** Bumped after a note is saved here, so the Brew Log (kept alive) shows it. */
  const notesRevision = ref(0)

  const addNote = () => {
    noteDialog.value = { open: true, busy: false, error: null }
  }

  /** Save the dialog's note; on a refusal the dialog stays open with the reason. */
  const saveNote = async (payload: AnnotationPayload) => {
    const state = noteDialog.value
    state.busy = true
    state.error = null
    try {
      await notesApi.create(payload)
      state.open = false
      notesRevision.value++
      toast.success(tx('Note saved'))
    } catch (err: unknown) {
      state.error = (err as { message?: string } | null)?.message ?? tx('The note was not saved')
    } finally {
      state.busy = false
    }
  }

  /**
   * The header menu's "Schedule" (#637): the Brew Schedule card is on the
   * planning phase, so view that phase and bring the card into view. It did
   * nothing at all: the handler was empty. The phase and the card come in files
   * of their own: opened for the first time they are there a moment later (#468).
   */
  const openSchedule = async () => {
    viewingPhase.value = 'planning'
    await nextTick()
    const card = () => document.getElementById(BREW_SCHEDULE_ID)
    for (let wait = 0; wait < 100 && !card() && viewingPhase.value === 'planning'; wait++) {
      await new Promise((resolve) => setTimeout(resolve, 50))
    }
    card()?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  /**
   * "Delete Batch" in the header menu (#497). `BatchDeleteDialog` asks and
   * deletes, as on the batch list. The menu item is not offered to a viewer at
   * all (BatchHeader), and this checks again so nothing else can open it for one.
   */
  const batchToDelete = ref<Batch | null>(null)
  const confirmDeleteBatch = () => {
    if (canWrite.value) batchToDelete.value = batch.value
  }
  const handleDeleted = () => {
    batchToDelete.value = null
    router.push('/batches')
  }

  // Load batch on mount. Always as the one that was opened last, also when it
  // is still here from before: the answer for another may be on its way (#353).
  onMounted(async () => {
    await fetchOne(batchId)
    if (batch.value) error.value = null
    await loadTasks()
    await loadHistory()
  })

  return {
    currentBatch: batch,
    readOnly,
    error,
    viewingPhase,
    history,
    archiving,
    showEditDialog,
    fetchBatch,
    handleViewPhase,
    startBrewDay,
    stock,
    confirmStock,
    startFermentation,
    startConditioning,
    handlePackaged,
    handleConditioningSaved,
    completeBatch,
    goBack,
    archiveBatch,
    handleTasteSaved,
    handleBatchUpdate,
    handlePlanningUpdate,
    editSaving,
    saveEditDialog,
    noteDialog,
    notesRevision,
    addNote,
    saveNote,
    openSchedule,
    batchToDelete,
    confirmDeleteBatch,
    handleDeleted,
    ...taskList,
  }
}
