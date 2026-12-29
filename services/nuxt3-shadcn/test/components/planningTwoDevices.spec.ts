/**
 * Two devices planning one batch (#307): this page shows 20 L and 30 g while
 * the other one changes the batch. The planning phase with its real
 * composables over a server that keeps the rules of `batch_service`
 * (`_refuse_if_replanned`, `set_ingredient_amount`).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount, type VueWrapper } from '@vue/test-utils'
import { h, type SetupContext } from 'vue'
import BatchPlanningPhase from '@/components/batch/BatchPlanningPhase.vue'
import HopsCard from '@/components/batch/planning/HopsCard.vue'
import BatchInfoCard from '@/components/batch/planning/BatchInfoCard.vue'
import type { ConfirmRequest } from '@/components/ConfirmDialog.vue'
import { useApi } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useBatchNotesBox } from '@/composables/useBatchNotesBox'
import { useBatchEquipmentSelection } from '@/composables/useBatchEquipmentSelection'
import { __resetBatchOutbox, useBatchOutbox } from '@/composables/useBatchOutbox'
import { useToast } from '@/composables/useToast'
import { brewDayChangeText } from '@/lib/brewDayChanges'
import { withPlanned } from '@/lib/plannedChoices'
import { sheetIsOpen } from '@/composables/openSheets'
import { specGlobals } from '../utils/specGlobals'

const hop = (amount: number) => [{ id: 41, name: 'Citra', amount, alpha: 12, use: 'Boil', time: 10 }]
let server: Record<string, any>
let clock = 0
/** What the other device does. */
const elsewhere = (change: Record<string, unknown>) =>
  (server = { ...server, ...change, updated_at: new Date(++clock * 1000).toISOString() })

let sent: { url: string; body: any }[] = []
const answer = (status: number, body: unknown) => ({ ok: status < 300, status, statusText: '', json: async () => structuredClone(body) })

let online = true
/** Save, but let the answer get lost. */
let loseAnswer = false

async function respond(url: string, init: RequestInit = {}) {
  if (!online) throw new TypeError('Failed to fetch')
  const path = String(url)
  const body = init.body ? JSON.parse(String(init.body)) : undefined
  if (body) sent.push({ url: path, body })
  if (path === '/batches/7' && !body) return answer(200, server)
  if (path.includes('/ingredients/hops/') || path.endsWith('/scale')) {
    const { status, batch_size, amount } = body.base
    if (status !== server.status) return answer(409, { detail: 'Brew day has started since you opened this batch.' })
    if (batch_size !== server.batch_size) return answer(409, { detail: 'scaled' })
    if (path.endsWith('/scale')) {
      const factor = body.target_batch_size / server.batch_size
      return answer(200, elsewhere({ batch_size: body.target_batch_size, inventory_hops: hop(server.inventory_hops[0].amount * factor) }))
    }
    // The amount that is there already is no conflict (`merge_fields`).
    if (![amount, body.amount].includes(server.inventory_hops[0].amount)) return answer(409, { detail: 'changed' })
    const saved = elsewhere({ inventory_hops: hop(body.amount) })
    if (loseAnswer) throw new TypeError('Failed to fetch')
    return answer(200, saved)
  }
  return answer(200, [])
}

let asked: ConfirmRequest[] = []
let say = true
let wrapper: VueWrapper
const Page = {
  setup() {
    const { currentBatch } = useBatches()
    const { unsaved } = useBatchOutbox()
    // As the batch page does (`useBatchDetail`).
    return () => h(BatchPlanningPhase, { batch: withPlanned(currentBatch.value!, unsaved(7)) as never })
  },
}
const Asked = {
  setup(_: unknown, { expose }: SetupContext) {
    expose({ ask: async (question: ConfirmRequest) => { asked.push(question); expect(sheetIsOpen.value).toBe(true); return say } })
    return () => null
  },
}

const row = () => (wrapper.findComponent(HopsCard).props('rows') as { amount: number }[])[0]
const box = (text: string) => ({ target: { value: text } })
async function type(text: string) {
  wrapper.findComponent(HopsCard).vm.$emit('amount-input', 0, box(text))
  await flushPromises()
}
async function leave(text: string) {
  wrapper.findComponent(HopsCard).vm.$emit('amount-commit', 0, box(text))
  await flushPromises()
}

beforeEach(async () => {
  specGlobals.clearNuxtState?.()
  localStorage.clear()
  __resetBatchOutbox()
  useToast().clear()
  online = true
  loseAnswer = false
  sent = []
  asked = []
  say = true
  server = { id: 7, batch_name: 'One', batch_number: 1, brewer: 'Sam', batch_size: 20, status: 'planning', inventory_hops: hop(30), inventory_fermentables: [], inventory_miscs: [], recipe: {} }
  elsewhere({})
  vi.stubGlobal('fetch', vi.fn(respond))
  Object.assign(specGlobals, {
    useApi, useBatches, useToast, useBatchNotesBox, useBatchEquipmentSelection,
    useApiConfig: () => ({ apiBaseUrl: '', normalizePath: (p: string) => p, buildUrl: (p: string) => p }),
    useInventoryLedger: () => ({ fetchBatchStock: async () => [], fetchWantedItems: async () => [] }),
  })
  useState<unknown>('current-user', () => null).value = { id: 1, role: 'brewer' }
  useBatches().currentBatch.value = structuredClone(server) as never
  wrapper = shallowMount(Page, { global: { stubs: { BatchPlanningPhase: false, ConfirmDialog: Asked } } })
  await flushPromises()
})
afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
})

describe('an amount on an outdated planning page', () => {
  it('is saved without a question when nothing changed, twice in a row too', async () => {
    await type('35')
    wrapper.findComponent(HopsCard).vm.$emit('amount-commit', 0, box('35'))
    await leave('40')
    expect(asked).toEqual([])
    expect(server.inventory_hops[0].amount).toBe(40)
    expect(row().amount).toBe(40)
  })

  it.each([[true, 35], [false, 60]])('asks when the batch was scaled: %s', async (yes, amount) => {
    say = yes
    await type('35')
    elsewhere({ batch_size: 40, inventory_hops: hop(60) })
    await leave('35')

    expect(asked).toHaveLength(1)
    expect(asked[0].description).toBe('It is 40 L now, and was 20 L when you typed. Citra is 60 g at the new size.')
    expect(server.inventory_hops[0].amount).toBe(amount)
    expect(row().amount).toBe(amount)
    expect(wrapper.findComponent(BatchInfoCard).props('targetBatchSize')).toBe(40)
  })

  it('asks when the other device was seen while it was typed', async () => {
    await type('35')
    elsewhere({ batch_size: 40, inventory_hops: hop(60) })
    await useBatches().reloadOne(7, { onlyNewer: true })
    await flushPromises()
    expect(row().amount).toBe(35)
    await leave('35')
    expect(asked).toHaveLength(1)
  })

  it('asks when the same amount was changed', async () => {
    elsewhere({ inventory_hops: hop(50) })
    await type('35')
    await leave('35')
    expect(asked[0]).toMatchObject({ confirmLabel: 'Save 35 g', cancelLabel: 'Keep 50 g' })
    expect(server.inventory_hops[0].amount).toBe(35)
  })

  it('leaves a brew that has started alone', async () => {
    elsewhere({ status: 'brewing' })
    await type('35')
    await leave('35')
    expect(asked).toEqual([])
    expect(server.inventory_hops[0].amount).toBe(30)
    expect(row().amount).toBe(30)
    expect(useToast().toasts.value.map((t) => t.message)).toEqual([
      'The amount was not saved: Brew day has started since you opened this batch.',
    ])
  })

  it('takes an amount typed while this page itself scales the batch', async () => {
    const info = wrapper.findComponent(BatchInfoCard)
    info.vm.$emit('update:targetBatchSize', 40)
    await flushPromises()
    info.vm.$emit('apply-scaling')
    wrapper.findComponent(HopsCard).vm.$emit('amount-input', 0, box('70'))
    await leave('70')
    expect(asked).toEqual([])
    expect(server).toMatchObject({ batch_size: 40, inventory_hops: hop(70) })
  })
})

describe('an amount typed without a connection', () => {
  const messages = () => useToast().toasts.value.map(({ title, message }) => [title, message])
  const waiting = () => useBatchOutbox().unsaved(7)

  it('stays, is named as not saved yet, and is sent when the connection is back', async () => {
    online = false
    await type('35')
    await leave('35')
    expect(row().amount).toBe(35)
    expect(messages()).toEqual([])
    expect(Object.keys(waiting()).map((path) => brewDayChangeText(path)?.label)).toEqual(['Ingredient amounts'])

    // The page is opened again: the plan is read as it was, with this on top.
    __resetBatchOutbox()
    expect(withPlanned(server as never, waiting()).inventory_hops?.[0]?.amount).toBe(35)

    online = true
    await useBatchOutbox().sendAll()
    await flushPromises()
    expect(server.inventory_hops[0].amount).toBe(35)
    expect(waiting()).toEqual({})
    expect(row().amount).toBe(35)
  })

  it('is not written over what another device saved meanwhile, and says so', async () => {
    online = false
    await type('35')
    await leave('35')
    elsewhere({ inventory_hops: hop(50) })
    online = true
    await useBatchOutbox().sendAll()
    await flushPromises()
    expect(server.inventory_hops[0].amount).toBe(50)
    expect(row().amount).toBe(50)
    expect(messages()).toEqual([['Ingredient amounts: not saved', 'changed']])
  })

  it('does not take its own save for another device when the answer got lost', async () => {
    loseAnswer = true
    await type('35')
    await leave('35')
    expect(server.inventory_hops[0].amount).toBe(35)
    loseAnswer = false
    await type('40')
    await leave('40')
    expect(server.inventory_hops[0].amount).toBe(40)
    expect(row().amount).toBe(40)
    expect(messages()).toEqual([])
    expect(waiting()).toEqual({})
  })

  it('is sent before the batch is scaled', async () => {
    online = false
    await type('35')
    await leave('35')
    online = true
    const info = wrapper.findComponent(BatchInfoCard)
    info.vm.$emit('update:targetBatchSize', 40)
    await flushPromises()
    info.vm.$emit('apply-scaling')
    await flushPromises()
    expect(server).toMatchObject({ batch_size: 40, inventory_hops: hop(70) })
    expect(waiting()).toEqual({})
  })
})

it('is not scaled over a size from another device, and shows that one', async () => {
  elsewhere({ batch_size: 40, inventory_hops: hop(60) })
  const info = wrapper.findComponent(BatchInfoCard)
  info.vm.$emit('update:targetBatchSize', 25)
  await flushPromises()
  info.vm.$emit('apply-scaling')
  await flushPromises()
  expect(server.batch_size).toBe(40)
  expect(info.props('targetBatchSize')).toBe(40)
  expect(row().amount).toBe(60)
})

it('sends only the box of the info row that was changed', async () => {
  const phase = wrapper.findComponent(BatchPlanningPhase)
  const info = wrapper.findComponent(BatchInfoCard)
  info.vm.$emit('save-info')
  info.vm.$emit('update:batchName', 'Two')
  await flushPromises()
  info.vm.$emit('save-info')
  expect(phase.emitted('update-batch')).toEqual([[{ batch_name: 'Two' }]])
})
