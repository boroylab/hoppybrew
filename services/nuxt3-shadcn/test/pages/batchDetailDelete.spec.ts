/**
 * "Delete Batch" in a batch page's own menu deletes the batch (#497).
 *
 * The page's own dialog asks (`BatchDeleteDialog`, which the batch list uses
 * too), lists what was taken from stock for the batch and sends the delete
 * with what happens to it (#238). Only then does the page go to the list.
 *
 * The page is mounted shallow with the real `useBatches` and `useApi` over a
 * stubbed `fetch`, so the request asserted is the one the app sends.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount, type VueWrapper } from '@vue/test-utils'
import { useApi } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import BatchDeleteDialog from '@/components/batch/BatchDeleteDialog.vue'
import BatchHeader from '@/components/batch/BatchHeader.vue'
import BatchDetailPage from '@/pages/batches/[id]/index.vue'
import { preloadBatchPhases } from '@/components/batch/phaseChunks'
import { specGlobals } from '../utils/specGlobals'

// The page loads its phases as async chunks (#647); have them loaded before
// any test, so none is still loading when the test environment is torn down.
beforeAll(() => preloadBatchPhases())

const { push } = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push, replace: vi.fn(), back: vi.fn() }),
}))

const BATCH = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  status: 'conditioning',
  recipe: { name: 'Citrus IPA' },
}

type Reply = { status: number; body?: unknown }

/** Answers by method and path; records every request. */
function installFetch(routes: Record<string, Reply>) {
  const calls: { method: string; url: string }[] = []
  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = (init.method || 'GET').toUpperCase()
    calls.push({ method, url })
    // The ledger's own API helper keeps the `/api` in front.
    const reply = routes[`${method} ${url.replace(/^\/api/, '')}`] ?? { status: 200, body: [] }
    return {
      ok: reply.status >= 200 && reply.status < 300,
      status: reply.status,
      statusText: reply.status === 200 ? 'OK' : 'Error',
      json: () => Promise.resolve(reply.body ?? {}),
    }
  })
  vi.stubGlobal('fetch', fetchMock)
  return calls
}

function setRole(role: string | null) {
  useState<unknown>('current-user', () => null).value = role
    ? { id: 1, username: 'u', role, full_name: 'U' }
    : null
  useState<boolean>('current-user-loaded', () => false).value = true
}

async function mountPage(batch = BATCH) {
  installFetchFor(batch)
  const dialogPart = { template: '<div><slot /></div>' }
  wrapper = shallowMount(BatchDetailPage, {
    global: {
      stubs: {
        BatchDeleteDialog,
        AlertDialog: { emits: ['update:open'], template: '<div data-testid="ask"><slot /></div>' },
        AlertDialogContent: dialogPart, AlertDialogHeader: dialogPart, AlertDialogTitle: dialogPart,
        AlertDialogDescription: dialogPart, AlertDialogFooter: dialogPart,
        AlertDialogCancel: { template: '<button><slot /></button>' },
        Button: { template: '<button><slot /></button>' },
      },
    },
  })
  await flushPromises()
  return wrapper
}

async function askToDelete(batch = BATCH) {
  const page = await mountPage(batch)
  page.findComponent(BatchHeader).vm.$emit('delete')
  await flushPromises()
  await flushPromises()
  return page
}
const press = async (page: VueWrapper, testid: string) => {
  await page.get(`[data-testid="${testid}"]`).trigger('click')
  await flushPromises()
}

let wrapper: VueWrapper
let stockReply: Reply = { status: 200, body: [] }
const TAKEN = [
  {
    inventory_item_type: 'fermentable', inventory_item_id: 5, name: 'Pale Malt', amount: 4.8, unit: 'kg', on_hand: 5.2,
    status: 'taken', taken: { quantity: 4.8, unit: 'kg', stock_item_name: 'Pale Malt' },
  },
  { inventory_item_type: 'hop', inventory_item_id: 6, name: 'Citra', amount: 40, unit: 'g', on_hand: 0, status: 'open' },
]

let deleteReply: Reply = { status: 200, body: { message: 'Batch deleted successfully' } }
let calls: { method: string; url: string }[] = []

function installFetchFor(batch: typeof BATCH) {
  calls = installFetch({
    [`GET /batches/${batch.id}`]: { status: 200, body: batch },
    [`GET /batches/${batch.id}/stock`]: stockReply,
    [`DELETE /batches/${batch.id}`]: deleteReply,
    [`DELETE /batches/${batch.id}?return_stock=true`]: deleteReply,
  })
}

const deletes = () => calls.filter((call) => call.method === 'DELETE')

describe('Delete Batch on the batch page (#497)', () => {
  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    useToast().clear()
    deleteReply = { status: 200, body: { message: 'Batch deleted successfully' } }
    stockReply = { status: 200, body: [] }
    push.mockReset()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
      buildUrl: (p: string) => p,
    }))
    specGlobals.useApi = useApi
    specGlobals.useBatches = useBatches
    specGlobals.useToast = useToast
    specGlobals.useHead = vi.fn()
    setRole('brewer')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    useToast().clear()
  })

  it('asks, sends DELETE /batches/{id}, then goes back to /batches', async () => {
    const page = await askToDelete()

    expect(page.get('[data-testid="ask"]').text()).toContain('Delete "Citrus IPA (batch #12)"?')
    // Nothing was taken from stock, so nothing is said about it.
    expect(page.find('[data-testid="batch-delete-stock"]').exists()).toBe(false)
    expect(deletes()).toEqual([])
    await press(page, 'batch-delete-confirm')

    expect(deletes()).toEqual([{ method: 'DELETE', url: '/batches/7' }])
    expect(push).toHaveBeenCalledWith('/batches')
  })

  it('sends nothing and stays when the brewer says no', async () => {
    const page = await askToDelete()
    page.findComponent(BatchDeleteDialog).vm.$emit('close')
    await flushPromises()

    expect(page.find('[data-testid="ask"]').exists()).toBe(false)
    expect(deletes()).toEqual([])
    expect(push).not.toHaveBeenCalled()
  })

  it.each([
    ['batch-delete-put-back', '/batches/7?return_stock=true'],
    ['batch-delete-leave', '/batches/7'],
  ])('says what was taken from stock, and %s sends %s', async (button, url) => {
    stockReply = { status: 200, body: TAKEN }
    const page = await askToDelete()

    const stock = page.get('[data-testid="batch-delete-stock"]').text()
    expect(stock).toContain('4.8 kg from Pale Malt')
    expect(stock).not.toContain('Citra')
    // Two named buttons, and no plain "Delete" beside them.
    expect(page.find('[data-testid="batch-delete-confirm"]').exists()).toBe(false)
    await press(page, button)

    expect(deletes()).toEqual([{ method: 'DELETE', url }])
    expect(push).toHaveBeenCalledWith('/batches')
  })

  it('says so when the stock cannot be read, and still deletes', async () => {
    stockReply = { status: 500, body: { detail: 'no' } }
    const page = await askToDelete()

    expect(page.find('[data-testid="batch-delete-unread"]').exists()).toBe(true)
    await press(page, 'batch-delete-confirm')
    expect(deletes()).toEqual([{ method: 'DELETE', url: '/batches/7' }])
  })

  it('stays on the batch, with the toast, when the server refuses', async () => {
    deleteReply = { status: 500, body: { detail: 'Database is read-only' } }
    const page = await askToDelete()
    await press(page, 'batch-delete-confirm')

    expect(deletes()).toHaveLength(1)
    expect(push).not.toHaveBeenCalled()
    expect(useToast().toasts.value.map((t) => t.message)).toContain(
      'Database is read-only'
    )
    // Not the full-page "Error Loading Batch": the batch is still there.
    expect(page.text()).not.toContain('Error Loading Batch')
    expect(page.findComponent(BatchHeader).exists()).toBe(true)
  })

  it('does nothing for a viewer, even if something emits delete', async () => {
    setRole('viewer')
    const page = await askToDelete()

    expect(page.find('[data-testid="ask"]').exists()).toBe(false)
    expect(deletes()).toEqual([])
    expect(push).not.toHaveBeenCalled()
  })
})
