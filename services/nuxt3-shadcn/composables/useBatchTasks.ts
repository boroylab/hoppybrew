/**
 * The batch page's task list (the Brew Schedule card): the tasks, adding,
 * completing, editing and removing one, sub-tasks, and the usual ones.
 *
 * Extracted from pages/batches/[id]/index.vue with the requests unchanged
 * (#66); the state lives on the page, the pure parts are in batchSchedule.ts.
 */
import { computed, ref } from 'vue'
import { batchSeedTaskBodies, batchSubtasksOf, replaceBatchTask } from '~/composables/batchSchedule'
import type { ScheduleHop, TaskMove } from '~/composables/batchSchedule'
import type { BatchTask, BatchTaskCreate, BatchTaskUpdate } from '~/composables/useBatches'

export interface BatchTasksOptions {
  batchId: string
  /** The batch's brew date, which dates the default tasks. */
  brewDate: () => string | Date | null | undefined
  /** The batch's hop additions: the default Dry Hop is only added for a dry hop. */
  hops?: () => readonly ScheduleHop[] | null | undefined
  /** The batch's `beverage_type`: a cider's default schedule has no water day. */
  beverageType?: () => string | null | undefined
  fetchTasks: (batchId: string | number) => Promise<BatchTask[]>
  createTask: (batchId: string | number, data: BatchTaskCreate) => Promise<BatchTask | null>
  updateTask: (
    batchId: string | number,
    taskId: number,
    data: BatchTaskUpdate,
    onRefused?: (reason: string) => void
  ) => Promise<BatchTask | null>
  /** Whether it was deleted: a refused one stays on the list. */
  deleteTask: (batchId: string | number, taskId: number) => Promise<boolean>
  /** A task got another day in the edit dialog, which can be a date of the batch itself (#393). */
  onDayChanged?: () => Promise<void> | void
}

export function useBatchTasks(options: BatchTasksOptions) {
  const { batchId, brewDate, hops, beverageType, fetchTasks, createTask, updateTask, deleteTask, onDayChanged } = options

  // ── Inline task list ───────────────────────────────────────────────────────────
  const tasks        = ref<BatchTask[]>([])
  const tasksLoading = ref(false)
  const taskSavingId = ref<number | null>(null)
  const newTaskTitle = ref('')
  const addingTask   = ref(false)
  const seeding      = ref(false)
  const editingTask        = ref<BatchTask | null>(null)
  const showTaskEditDialog = ref(false)
  /** The last save from the edit dialog was refused: it stays open and says so. */
  const taskEditFailed     = ref(false)
  const taskEditReason     = ref('')

  async function loadTasks() {
    tasksLoading.value = true
    tasks.value = await fetchTasks(batchId)
    tasksLoading.value = false
  }

  async function toggleTaskComplete(task: BatchTask) {
    taskSavingId.value = task.id
    const completed_at = task.completed_at ? null : new Date().toISOString()
    const updated = await updateTask(batchId, task.id, { completed_at })
    if (updated) replaceBatchTask(tasks.value, task.id, updated)
    taskSavingId.value = null
  }

  async function removeTask(task: BatchTask) {
    if (!(await deleteTask(batchId, task.id))) return
    // Its sub-tasks went with it.
    tasks.value = tasks.value.filter(t => t.id !== task.id && t.parent_id !== task.id)
  }

  function openTaskEdit(task: BatchTask) {
    editingTask.value = task
    taskEditFailed.value = false
    taskEditReason.value = ''
    showTaskEditDialog.value = true
  }

  /**
   * Save what the task edit dialog sends for the task it was opened on. The
   * dialog closes once it is saved; a refused save keeps it open with what
   * was typed (#176).
   */
  async function saveTaskFromDialog(data: BatchTaskUpdate) {
    const task = editingTask.value
    if (!task || taskSavingId.value === task.id) return
    taskEditFailed.value = false
    taskEditReason.value = ''
    taskSavingId.value = task.id
    const before = task.scheduled_date
    let refused = ''
    const updated = await updateTask(batchId, task.id, data, (reason) => { refused = reason })
    taskSavingId.value = null
    if (updated) replaceBatchTask(tasks.value, task.id, updated)
    // Closed, or opened on another task, while this one was being saved.
    if (editingTask.value?.id !== task.id) return
    if (!updated) {
      taskEditFailed.value = true
      taskEditReason.value = refused
      return
    }
    showTaskEditDialog.value = false
    editingTask.value = null
    if (updated.scheduled_date !== before) await onDayChanged?.()
  }

  async function addTask() {
    const title = newTaskTitle.value.trim()
    // Enter pressed twice adds it once.
    if (!title || addingTask.value) return
    addingTask.value = true
    const created = await createTask(batchId, { title, sort_order: tasks.value.length })
    addingTask.value = false
    // Refused: the title stays in the box, to try again.
    if (!created) return
    tasks.value.push(created)
    newTaskTitle.value = ''
  }

  /** The usual tasks that are not on the list. One renamed by the brewer still has its milestone. */
  const usualTasksLeft = computed(() =>
    batchSeedTaskBodies(brewDate(), tasks.value.length, hops?.(), beverageType?.()).filter(
      (usual) => !tasks.value.some(
        (task) => !task.parent_id
          && (task.title === usual.title || (!!usual.milestone_type && task.milestone_type === usual.milestone_type))
      )
    )
  )

  async function seedDefaults() {
    seeding.value = true
    const results = await Promise.all(usualTasksLeft.value.map(body => createTask(batchId, body)))
    tasks.value.push(...results.filter(Boolean) as BatchTask[])
    seeding.value = false
  }

  /** Give each task its new day. False when one of them was refused. */
  async function moveTasks(moves: TaskMove[]): Promise<boolean> {
    const saved = await Promise.all(
      moves.map(({ task, scheduled_date }) => updateTask(batchId, task.id, { scheduled_date }))
    )
    saved.forEach(updated => { if (updated) replaceBatchTask(tasks.value, updated.id, updated) })
    return saved.every(Boolean)
  }

  // Per-parent "add subtask" state
  const addingSubtaskFor  = ref<number | null>(null)
  const newSubtaskTitle   = ref('')

  async function addSubtask(parentTask: BatchTask) {
    const title = newSubtaskTitle.value.trim()
    if (!title) { addingSubtaskFor.value = null; return }
    addingSubtaskFor.value = null
    newSubtaskTitle.value = ''
    const created = await createTask(batchId, {
      title,
      parent_id: parentTask.id,
      sort_order: batchSubtasksOf(tasks.value, parentTask.id).length,
    })
    if (created) {
      tasks.value.push(created)
    } else if (addingSubtaskFor.value === null) {
      // Refused: the box is back with the title in it, to try again.
      addingSubtaskFor.value = parentTask.id
      newSubtaskTitle.value = title
    }
  }

  return {
    tasks,
    tasksLoading,
    taskSavingId,
    newTaskTitle,
    addingTask,
    seeding,
    editingTask,
    showTaskEditDialog,
    taskEditFailed,
    taskEditReason,
    loadTasks,
    toggleTaskComplete,
    removeTask,
    openTaskEdit,
    saveTaskFromDialog,
    addTask,
    usualTasksLeft,
    seedDefaults,
    moveTasks,
    addingSubtaskFor,
    newSubtaskTitle,
    addSubtask,
  }
}
