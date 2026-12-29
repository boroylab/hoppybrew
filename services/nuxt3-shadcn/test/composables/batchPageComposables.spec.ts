/**
 * The batch page's stateful composables (#66), split out of
 * pages/batches/[id]/index.vue: useBatchTasks (the Brew Schedule's task list)
 * and useBatchDetail (the batch, the viewed phase, the history, transitions,
 * Duplicate). The page-level specs in test/pages/batchDetail*.spec.ts cover
 * the mount requests, the header note and Delete.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'

import { useApi } from '@/composables/useApi'
import { useOpenSheet } from '@/composables/openSheets'
import { useBatchDetail } from '@/composables/useBatchDetail'
import { useBatches, type BatchTask, type BatchTaskCreate, type BatchTaskUpdate } from '@/composables/useBatches'
import { useBatchTasks } from '@/composables/useBatchTasks'
import { useToast } from '@/composables/useToast'
import { specGlobals } from '../utils/specGlobals'

const { push } = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push, replace: vi.fn(), back: vi.fn() }),
}))

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

const task = (id: number, extra: Partial<BatchTask> = {}): BatchTask => ({
  id,
  batch_id: 7,
  parent_id: null,
  title: `Task ${id}`,
  is_milestone: false,
  milestone_type: null,
  scheduled_date: null,
  duration_days: null,
  completed_at: null,
  notes: null,
  sort_order: id,
  ...extra,
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('useBatchTasks', () => {
  let nextId: number
  let stored: BatchTask[]
  const fetchTasks = vi.fn(async () => stored)
  const createTask = vi.fn(async (_batchId: string | number, data: BatchTaskCreate): Promise<BatchTask | null> =>
    task(nextId++, data as Partial<BatchTask>))
  const updateTask = vi.fn(async (_batchId: string | number, id: number, data: BatchTaskUpdate, _onRefused?: (reason: string) => void): Promise<BatchTask | null> =>
    task(id, { ...data, title: data.title ?? `Task ${id}` }))
  const deleteTask = vi.fn(async () => true)

  const setup = (
    brewDate: string | null = '2026-12-20',
    hops: Array<{ use?: string; time?: number }> = [{ use: 'Boil', time: 60 }],
    onDayChanged?: () => void
  ) =>
    useBatchTasks({
      batchId: '7', brewDate: () => brewDate, hops: () => hops,
      fetchTasks, createTask, updateTask, deleteTask, onDayChanged,
    })

  beforeEach(() => {
    nextId = 100
    stored = [task(1), task(2), task(3, { parent_id: 2 })]
    for (const mock of [fetchTasks, createTask, updateTask, deleteTask]) mock.mockClear()
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-12T12:00:00Z'))
  })

  it('loads the tasks, showing the spinner meanwhile', async () => {
    const list = setup()
    const loading = list.loadTasks()
    expect(list.tasksLoading.value).toBe(true)
    await loading
    expect(fetchTasks).toHaveBeenCalledWith('7')
    expect(list.tasks.value.map((t) => t.id)).toEqual([1, 2, 3])
    expect(list.tasksLoading.value).toBe(false)
  })

  it('completes a task now, and un-completes a done one', async () => {
    const list = setup()
    await list.loadTasks()
    await list.toggleTaskComplete(list.tasks.value[0])
    expect(updateTask).toHaveBeenLastCalledWith('7', 1, { completed_at: '2026-12-12T12:00:00.000Z' })
    expect(list.tasks.value[0].completed_at).toBe('2026-12-12T12:00:00.000Z')
    expect(list.taskSavingId.value).toBeNull()

    await list.toggleTaskComplete(list.tasks.value[0])
    expect(updateTask).toHaveBeenLastCalledWith('7', 1, { completed_at: null })
    expect(list.tasks.value[0].completed_at).toBeNull()
  })

  it('marks the task being saved, and keeps the row when the save is refused', async () => {
    const list = setup()
    await list.loadTasks()
    let release!: (value: BatchTask | null) => void
    updateTask.mockImplementationOnce(() => new Promise<BatchTask | null>((resolve) => { release = resolve }))
    const saving = list.toggleTaskComplete(list.tasks.value[1])
    expect(list.taskSavingId.value).toBe(2)
    release(null)
    await saving
    expect(list.taskSavingId.value).toBeNull()
    expect(list.tasks.value[1].completed_at).toBeNull()
  })

  it('removes a task after the request', async () => {
    const list = setup()
    await list.loadTasks()
    await list.removeTask(list.tasks.value[0])
    expect(deleteTask).toHaveBeenCalledWith('7', 1)
    expect(list.tasks.value.map((t) => t.id)).toEqual([2, 3])
  })

  it('keeps a task on the list when its delete is refused, and takes its sub-tasks along when not', async () => {
    const list = setup()
    await list.loadTasks()
    deleteTask.mockResolvedValueOnce(false)
    await list.removeTask(list.tasks.value[1])
    expect(list.tasks.value.map((t) => t.id)).toEqual([1, 2, 3])
    await list.removeTask(list.tasks.value[1])
    expect(list.tasks.value.map((t) => t.id)).toEqual([1])
  })

  it('adds a task once when Enter is pressed twice', async () => {
    const list = setup()
    await list.loadTasks()
    list.newTaskTitle.value = 'Buy CO2'
    await Promise.all([list.addTask(), list.addTask()])
    expect(createTask).toHaveBeenCalledTimes(1)
  })

  it('keeps what was typed when a new task or sub-task is refused', async () => {
    const list = setup()
    await list.loadTasks()
    createTask.mockResolvedValueOnce(null)
    list.newTaskTitle.value = 'Buy CO2'
    await list.addTask()
    expect(list.newTaskTitle.value).toBe('Buy CO2')
    expect(list.addingTask.value).toBe(false)

    createTask.mockResolvedValueOnce(null)
    list.addingSubtaskFor.value = 2
    list.newSubtaskTitle.value = 'Mill the grain'
    await list.addSubtask(list.tasks.value[1])
    expect(list.addingSubtaskFor.value).toBe(2)
    expect(list.newSubtaskTitle.value).toBe('Mill the grain')
  })

  it('adds a task at the end, trimmed, and empties the box', async () => {
    const list = setup()
    await list.loadTasks()
    list.newTaskTitle.value = '  Buy CO2 '
    await list.addTask()
    expect(createTask).toHaveBeenCalledWith('7', { title: 'Buy CO2', sort_order: 3 })
    expect(list.tasks.value.at(-1)?.title).toBe('Buy CO2')
    expect(list.newTaskTitle.value).toBe('')
    expect(list.addingTask.value).toBe(false)
  })

  it('does not add a task with a blank title', async () => {
    const list = setup()
    list.newTaskTitle.value = '   '
    await list.addTask()
    expect(createTask).not.toHaveBeenCalled()
    expect(list.newTaskTitle.value).toBe('   ')
  })

  it('adds a sub-task under its parent, ordered after the parent\'s other sub-tasks', async () => {
    const list = setup()
    await list.loadTasks()
    list.addingSubtaskFor.value = 2
    list.newSubtaskTitle.value = ' Mill the grain '
    await list.addSubtask(list.tasks.value[1])
    expect(createTask).toHaveBeenCalledWith('7', { title: 'Mill the grain', parent_id: 2, sort_order: 1 })
    expect(list.tasks.value.at(-1)).toMatchObject({ title: 'Mill the grain', parent_id: 2 })
    expect(list.addingSubtaskFor.value).toBeNull()
    expect(list.newSubtaskTitle.value).toBe('')
  })

  it('closes the sub-task box without a request when the title is blank', async () => {
    const list = setup()
    await list.loadTasks()
    list.addingSubtaskFor.value = 2
    list.newSubtaskTitle.value = '  '
    await list.addSubtask(list.tasks.value[1])
    expect(createTask).not.toHaveBeenCalled()
    expect(list.addingSubtaskFor.value).toBeNull()
  })

  it('opens the edit dialog on a task and saves what it sends', async () => {
    const list = setup()
    await list.loadTasks()
    list.openTaskEdit(list.tasks.value[1])
    expect(list.showTaskEditDialog.value).toBe(true)
    expect(list.editingTask.value?.id).toBe(2)

    await list.saveTaskFromDialog({ title: 'Renamed', duration_days: 2 })
    expect(updateTask).toHaveBeenCalledWith('7', 2, { title: 'Renamed', duration_days: 2 }, expect.any(Function))
    expect(list.tasks.value[1]).toMatchObject({ id: 2, title: 'Renamed', duration_days: 2 })
    expect(list.showTaskEditDialog.value).toBe(false)
    expect(list.editingTask.value).toBeNull()
    expect(list.taskSavingId.value).toBeNull()
  })

  it('keeps the edit dialog open when the save is refused, and closes it on the next try (#176)', async () => {
    const list = setup()
    await list.loadTasks()
    list.openTaskEdit(list.tasks.value[1])
    updateTask.mockResolvedValueOnce(null)
    await list.saveTaskFromDialog({ title: 'Renamed' })
    expect(list.showTaskEditDialog.value).toBe(true)
    expect(list.editingTask.value?.id).toBe(2)
    expect(list.taskEditFailed.value).toBe(true)
    expect(list.taskSavingId.value).toBeNull()
    expect(list.tasks.value[1].title).not.toBe('Renamed')

    await list.saveTaskFromDialog({ title: 'Renamed' })
    expect(list.taskEditFailed.value).toBe(false)
    expect(list.showTaskEditDialog.value).toBe(false)
    expect(list.tasks.value[1].title).toBe('Renamed')
  })

  it('says why a save was refused, and reads the batch again after a new day (#393)', async () => {
    const onDayChanged = vi.fn()
    const list = setup('2026-12-20', [], onDayChanged)
    await list.loadTasks()
    list.openTaskEdit(list.tasks.value[1])
    updateTask.mockImplementationOnce(async (_batchId, _id, _data, onRefused) => {
      onRefused?.('Brewed already.')
      return null
    })
    await list.saveTaskFromDialog({ title: 'Brew Day', scheduled_date: '2027-01-08' })
    expect(list.taskEditReason.value).toBe('Brewed already.')
    expect(onDayChanged).not.toHaveBeenCalled()

    await list.saveTaskFromDialog({ title: 'Brew Day', scheduled_date: '2027-01-08' })
    expect(list.taskEditReason.value).toBe('')
    expect(onDayChanged).toHaveBeenCalledTimes(1)

    list.openTaskEdit(list.tasks.value[1])
    await list.saveTaskFromDialog({ title: 'Brewing', scheduled_date: '2027-01-08' })
    expect(onDayChanged).toHaveBeenCalledTimes(1)
  })

  it('saves nothing from the dialog when no task is being edited', async () => {
    const list = setup()
    await list.saveTaskFromDialog({ title: 'Nobody' })
    expect(updateTask).not.toHaveBeenCalled()
  })

  it('seeds the ten default tasks (no Dry Hop for an all-boil batch), dated from the brew day, after the existing ones', async () => {
    const list = setup('2026-12-20')
    await list.loadTasks()
    const seeding = list.seedDefaults()
    expect(list.seeding.value).toBe(true)
    await seeding

    expect(createTask).toHaveBeenCalledTimes(10)
    expect(createTask.mock.calls.map((c) => c[1].title)).not.toContain('Dry Hop')
    expect(createTask.mock.calls[0]).toEqual(['7', {
      title: 'Preparation Day',
      is_milestone: false,
      milestone_type: null,
      scheduled_date: '2026-12-19',
      duration_days: 1,
      sort_order: 3,
    }])
    expect(createTask.mock.calls[9][1]).toMatchObject({ title: 'Ready to Drink', scheduled_date: '2027-01-19', sort_order: 12 })
    expect(list.tasks.value).toHaveLength(13)
    expect(list.seeding.value).toBe(false)
  })

  it('adds none of the usual tasks twice', async () => {
    // One written by hand under the same name, and a Kegging Day renamed.
    stored = [task(1, { title: 'Preparation Day' }), task(2, { title: 'Bottling', milestone_type: 'keg_day' })]
    const list = setup()
    await list.loadTasks()
    expect(list.usualTasksLeft.value).toHaveLength(8)
    await list.seedDefaults()
    expect(createTask).toHaveBeenCalledTimes(8)
    expect(createTask.mock.calls.map((c) => c[1].title)).not.toContain('Kegging Day')
    expect(list.usualTasksLeft.value).toHaveLength(0)
    await list.seedDefaults()
    expect(createTask).toHaveBeenCalledTimes(8)
  })

  it('keeps only the default tasks the server accepted', async () => {
    const list = setup(null)
    createTask.mockImplementationOnce(async () => null)
    await list.seedDefaults()
    expect(list.tasks.value).toHaveLength(9)
    expect(createTask.mock.calls.every((c) => c[1].scheduled_date === null)).toBe(true)
  })
})

describe('useBatchTasks Dry Hop', () => {
  it('adds Dry Hop when the batch has a dry-hop addition, timed from it', async () => {
    const created: unknown[] = []
    const list = useBatchTasks({
      batchId: '7',
      brewDate: () => '2026-12-20',
      hops: () => [{ use: 'Boil', time: 60 }, { use: 'Dry Hop', time: 4 }],
      fetchTasks: async () => [],
      createTask: async (_id, body) => { created.push(body); return { id: created.length, ...body } as never },
      updateTask: async () => null,
      deleteTask: async () => null,
    })
    await list.seedDefaults()
    expect(created).toHaveLength(11)
    // Four days in, out at the cold crash (day 14): in on day 10.
    expect(created).toContainEqual(expect.objectContaining({ title: 'Dry Hop', scheduled_date: '2026-12-30' }))
  })
})

describe('useBatchDetail', () => {
  const BATCH = {
    id: 7,
    batch_name: 'Citrus IPA',
    batch_number: 12,
    batch_size: 20,
    brewer: 'Alice',
    brew_date: '2026-12-20T09:00:00Z',
    status: 'planning',
    recipe_id: 3,
    og: 1.06,
    recipe: { name: 'Citrus IPA' },
  }

  type Reply = { status: number; body?: unknown }
  let calls: Array<{ method: string; url: string; body: unknown }>
  let routes: Record<string, Reply>

  const setup = async (options: Parameters<typeof useBatchDetail>[0] = {}) => {
    const detail = withSetup(() => useBatchDetail(options))
    await flushPromises()
    return detail
  }

  beforeEach(() => {
    calls = []
    routes = {
      'GET /batches/7': { status: 200, body: BATCH },
      'GET /batches/7/tasks': { status: 200, body: [task(1)] },
      'GET /batches/7/workflow': { status: 200, body: [{ id: 1, to_status: 'planning' }] },
    }
    push.mockReset()
    specGlobals.clearNuxtState?.()
    useToast().clear()
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = (init.method || 'GET').toUpperCase()
      calls.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
      const reply = routes[`${method} ${url}`] ?? { status: 200, body: [] }
      return {
        ok: reply.status >= 200 && reply.status < 300,
        status: reply.status,
        statusText: reply.status === 200 ? 'OK' : 'Error',
        json: () => Promise.resolve(reply.body ?? {}),
      }
    }))
    vi.stubGlobal('useApiConfig', () => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
      buildUrl: (p: string) => p,
    }))
    vi.stubGlobal('useApi', useApi)
    vi.stubGlobal('useBatches', useBatches)
    vi.stubGlobal('useToast', useToast)
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  afterEach(() => {
    useToast().clear()
  })

  it('loads the batch, then its tasks, then its history, and views the batch\'s own phase', async () => {
    const detail = await setup()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      'GET /batches/7',
      'GET /batches/7/tasks',
      'GET /batches/7/workflow',
    ])
    expect(detail.currentBatch.value?.batch_name).toBe('Citrus IPA')
    expect(detail.viewingPhase.value).toBe('planning')
    expect(detail.tasks.value.map((t) => t.id)).toEqual([1])
    expect(detail.history.value).toHaveLength(1)
  })

  it('views another phase without a request', async () => {
    const detail = await setup()
    calls.length = 0
    detail.handleViewPhase('fermenting')
    expect(detail.viewingPhase.value).toBe('fermenting')
    expect(calls).toEqual([])
  })

  /*
   * Another device packages the batch while a sheet is open here: moving on
   * would take the batch away from the sheet, and what was typed in it could
   * never be saved (#235).
   */
  it('waits under an open sheet, and follows the batch when it is closed', async () => {
    const detail = await setup()
    const open = ref(true)
    withSetup(() => useOpenSheet(() => open.value))

    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'conditioning' } }
    await withSetup(() => useBatches()).reloadOne('7')
    await nextTick()
    expect(detail.currentBatch.value?.status).toBe('conditioning')
    expect(detail.viewingPhase.value).toBe('planning')

    open.value = false
    await nextTick()
    expect(detail.viewingPhase.value).toBe('conditioning')
  })

  it('a sheet that goes away with its page no longer holds the next one', async () => {
    withSetup(() => useOpenSheet(() => true))
    hosts.pop()!.unmount()
    const detail = await setup()
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'brewing' } }
    await withSetup(() => useBatches()).reloadOne('7')
    await nextTick()
    expect(detail.currentBatch.value?.status).toBe('brewing')
    expect(detail.viewingPhase.value).toBe('brewing')
  })

  it('a failed history load does not replace the batch with the error card', async () => {
    routes['GET /batches/7/workflow'] = { status: 500, body: { detail: 'boom' } }
    const detail = await setup()
    expect(detail.history.value).toEqual([])
    expect(detail.error.value).toBeNull()
    expect(detail.currentBatch.value?.id).toBe(7)
  })

  it('Start Brew Day changes the status, then re-reads the batch and the history', async () => {
    const detail = await setup()
    routes['PUT /batches/7/status'] = { status: 200, body: { ...BATCH, status: 'brewing' } }
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'brewing' } }
    calls.length = 0
    await detail.startBrewDay()

    // First what it would take from stock (test/composables/batchStockAtBrew.spec.ts).
    expect(calls[0].url).toContain('/batches/7/stock')
    expect(calls.map((c) => `${c.method} ${c.url}`).filter((c) => !/stock|inventory/.test(c))).toEqual([
      'PUT /batches/7/status',
      'GET /batches/7',
      'GET /batches/7/workflow',
    ])
    // `today` is the brewer's calendar day, sent with every status change (#604).
    const status = calls.find((c) => c.method === 'PUT')
    expect(status?.body).toMatchObject({ status: 'brewing', today: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) })
    expect(detail.viewingPhase.value).toBe('brewing')
  })

  it('sends nothing when the batch is already in the phase asked for', async () => {
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'fermenting' } }
    const detail = await setup()
    calls.length = 0
    await detail.startFermentation()
    expect(calls).toEqual([])
  })

  it('a refused transition toasts the server\'s sentence and keeps the batch on the page', async () => {
    const detail = await setup()
    routes['PUT /batches/7/status'] = {
      status: 400,
      body: { detail: 'Invalid status transition from planning to conditioning' },
    }
    calls.length = 0
    await detail.startConditioning()

    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      'POST /batches/7/packaging-check',
      'PUT /batches/7/status',
      // It may have moved on elsewhere (#402).
      'GET /batches/7',
    ])
    expect(detail.error.value).toBeNull()
    expect(detail.currentBatch.value?.status).toBe('planning')
    const toasts = useToast().toasts.value
    expect(toasts).toHaveLength(1)
    expect(toasts[0]).toMatchObject({ variant: 'error', title: 'Could not change phase' })
    expect(toasts[0].message).toContain('Invalid status transition')
  })

  const STATUS_CALL = 'PUT /batches/7/status'
  const moved = () => calls.some((c) => `${c.method} ${c.url}` === STATUS_CALL)

  it.each(['fermentation_warning', 'no_gravity_warning'])(
    'asks before it moves a batch that may still ferment into conditioning (%s)',
    async (field) => {
      routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'fermenting' } }
      routes['POST /batches/7/packaging-check'] = { status: 200, body: { [field]: 'Not known.' } }
      const ask = vi.fn(async (_question: { title: string; description?: string }) => false)
      const detail = await setup({ ask })
      calls.length = 0

      await detail.startConditioning()
      expect(ask.mock.calls[0][0]).toMatchObject({
        title: 'Fermentation may not be finished',
        description: 'Not known.',
      })
      expect(moved()).toBe(false)

      ask.mockResolvedValue(true)
      await detail.startConditioning()
      expect(moved()).toBe(true)
    }
  )

  it('moves a finished batch into conditioning without a question, and when it cannot be checked', async () => {
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'fermenting' } }
    routes['POST /batches/7/packaging-check'] = { status: 200, body: { fermentation_warning: null, no_gravity_warning: null } }
    const ask = vi.fn(async () => false)
    const detail = await setup({ ask })
    calls.length = 0
    await detail.startConditioning()
    expect(moved()).toBe(true)

    routes['POST /batches/7/packaging-check'] = { status: 500, body: { detail: 'No' } }
    calls.length = 0
    await detail.startConditioning()
    expect(moved()).toBe(true)
    expect(ask).not.toHaveBeenCalled()
  })

  it('Archive waits for the transition and clears its flag whatever the answer', async () => {
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'complete' } }
    const detail = await setup()
    routes['PUT /batches/7/status'] = { status: 400, body: { detail: 'No' } }
    const archiving = detail.archiveBatch()
    expect(detail.archiving.value).toBe(true)
    await archiving
    expect(detail.archiving.value).toBe(false)
  })

  it('a saved packaging record re-reads the batch, the tasks and the history; a conditioning one the batch', async () => {
    const detail = await setup()
    calls.length = 0
    // No planned packaging date on the conditioning sheet any more (2.3.0),
    // so no task can have moved.
    await detail.handleConditioningSaved()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['GET /batches/7'])
    // Packaging is a transition with a history row, which dates the phase
    // (#637: the two handlers were the same function).
    calls.length = 0
    await detail.handlePackaged()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      'GET /batches/7', 'GET /batches/7/tasks', 'GET /batches/7/workflow',
    ])
    calls.length = 0
    await detail.handleTasteSaved()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['GET /batches/7'])
  })

  it('saves an edit and closes the edit dialog; the answer is the batch, so nothing is re-read', async () => {
    const detail = await setup()
    routes['PUT /batches/7'] = { status: 200, body: { ...BATCH, batch_name: 'Renamed' } }
    detail.showEditDialog.value = true
    calls.length = 0
    await detail.saveEditDialog({ batch_name: 'Renamed' })

    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['PUT /batches/7'])
    expect(calls[0].body).toEqual({ batch_name: 'Renamed' })
    expect(detail.showEditDialog.value).toBe(false)
    expect(detail.currentBatch.value?.batch_name).toBe('Renamed')
  })

  it('the Schedule menu item shows the planning phase, where the Brew Schedule is (#637)', async () => {
    const detail = await setup()
    detail.viewingPhase.value = 'fermenting'
    calls.length = 0
    const shown = detail.openSchedule()
    expect(detail.viewingPhase.value).toBe('planning')
    // The phase is fetched the first time it is shown: the card comes later (#468).
    await flushPromises()
    const card = document.createElement('div')
    card.id = 'batch-brew-schedule'
    card.scrollIntoView = vi.fn()
    document.body.appendChild(card)
    await shown
    card.remove()
    expect(card.scrollIntoView).toHaveBeenCalled()
    expect(calls).toEqual([])
  })
})
