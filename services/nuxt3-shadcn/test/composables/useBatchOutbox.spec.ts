/**
 * What is entered on a brew day reaches the server, whatever the connection
 * and the other devices do (#211, #212). Against a server that merges like the
 * real one (`test/utils/batchServer.ts`).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { __resetBatchOutbox, useBatchOutbox } from '@/composables/useBatchOutbox'
import { useToast } from '@/composables/useToast'
import { batchServer } from '../utils/batchServer'
import { specGlobals } from '../utils/specGlobals'

const PH = 'brew_day_state/mashPh'
let server: ReturnType<typeof batchServer>
const titles = () => useToast().toasts.value.map((toast) => toast.title)

/** The page is opened again: only what this device stored is left. */
function reload() {
  __resetBatchOutbox()
  return useBatchOutbox()
}

beforeEach(() => {
  localStorage.clear()
  __resetBatchOutbox()
  useToast().clear()
  specGlobals.clearNuxtState?.()
  server = batchServer({ id: 5, measured_og: null, brew_day_state: {} })
  specGlobals.fetch = vi.fn(server.fetch)
})
afterEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
})

describe('without a connection', () => {
  it('keeps a change through a reload and sends it when the server answers again', async () => {
    server.online = false
    const before = useBatchOutbox()
    before.change(5, { [PH]: { from: null, to: 5.4 }, measured_og: { from: null, to: 1.052 } })
    await before.send(5)
    expect(before.delayed(5)).toBe(true)
    expect(before.waiting.value).toBe(true)

    const after = reload()
    expect(Object.keys(after.unsaved(5))).toEqual([PH, 'measured_og'])
    server.online = true
    await after.sendAll()

    expect(server.state('mashPh')).toBe(5.4)
    expect(server.batch.measured_og).toBe(1.052)
    expect(after.unsaved(5)).toEqual({})
    expect(after.delayed(5)).toBe(false)
    expect(after.waiting.value).toBe(false)
  })

  it('says so of the batch it is about, also when another one was saved', async () => {
    const { change, send, delayed } = useBatchOutbox()
    server.online = false
    change(5, { measured_og: { from: null, to: 1.05 } })
    await send(5)
    server.online = true
    const other = batchServer({ id: 6, measured_og: null, brew_day_state: {} })
    specGlobals.fetch = vi.fn(other.fetch)
    change(6, { measured_og: { from: null, to: 1.04 } })
    await send(6)
    expect(other.batch.measured_og).toBe(1.04)
    expect([delayed(5), delayed(6)]).toEqual([true, false])
  })

  it('sends the last value only, and nothing when it was changed back', async () => {
    server.online = false
    const { change, send } = useBatchOutbox()
    change(5, { measured_og: { from: null, to: 1.05 } })
    change(5, { measured_og: { from: null, to: 1.052 } })
    server.online = true
    await send(5)
    expect(server.saves).toEqual([{ measured_og: 1.052, base: { measured_og: null } }])

    change(5, { measured_og: { from: 1.052, to: 1.06 } })
    change(5, { measured_og: { from: 1.052, to: 1.052 } })
    await send(5)
    expect(server.saves).toHaveLength(1)
  })

  it('does not take its own save for somebody else’s when the answer got lost', async () => {
    const { change, send, unsaved } = useBatchOutbox()
    server.loseAnswer = true
    change(5, { measured_og: { from: null, to: 1.05 } })
    await send(5)
    expect(server.batch.measured_og).toBe(1.05)

    server.loseAnswer = false
    change(5, { measured_og: { from: null, to: 1.052 } })
    await send(5)
    expect(server.batch.measured_og).toBe(1.052)
    expect(unsaved(5)).toEqual({})
    expect(titles()).toEqual([])
  })

  it('keeps it when the server has trouble of its own', async () => {
    const { change, send, unsaved } = useBatchOutbox()
    server.refuse = () => ({ status: 503 })
    change(5, { measured_og: { from: null, to: 1.05 } })
    await send(5)
    expect(unsaved(5).measured_og).toMatchObject({ to: 1.05 })
    expect(unsaved(5).measured_og.problem).toBeUndefined()
  })

  it('says that the page must stay open where nothing can be stored', async () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('full')
    })
    server.online = false
    const { change, send, kept, unsaved } = useBatchOutbox()
    change(5, { measured_og: { from: null, to: 1.05 } })
    await send(5)
    expect(kept.value).toBe(false)
    server.online = true
    await send(5)
    expect(server.batch.measured_og).toBe(1.05)
    expect(unsaved(5)).toEqual({})
  })
})

describe('with another device on the same brew day', () => {
  it('leaves what the other one did', async () => {
    server.elsewhere({ brew_day_state: { init: { grindGrains: true } }, measured_og: 1.05 })
    const { change, send } = useBatchOutbox()
    change(5, { [PH]: { from: null, to: 5.4 } })
    await send(5)
    expect(server.batch).toMatchObject({
      measured_og: 1.05,
      brew_day_state: { init: { grindGrains: true }, mashPh: 5.4 },
    })
  })

  it('asks about a value both entered, and takes the answer', async () => {
    const { change, send, unsaved, decide } = useBatchOutbox()
    for (const [keep, end] of [['here', 1.052], ['there', 1.048]] as const) {
      server.batch.measured_og = 1.048
      change(5, { measured_og: { from: null, to: 1.052 } })
      await send(5)
      expect(server.batch.measured_og).toBe(1.048)
      expect(unsaved(5).measured_og).toMatchObject({ to: 1.052, theirs: 1.048 })
      expect(titles()).toContain('Changed on another device too')
      // Not sent again by itself while the question is open.
      const before = server.saves.length
      await send(5)
      expect(server.saves).toHaveLength(before)

      await decide(5, 'measured_og', keep)
      expect(server.batch.measured_og).toBe(end)
      expect(unsaved(5)).toEqual({})
    }
  })
})

it('keeps a refused value with the reason, and still saves the brew day', async () => {
  const { change, send, unsaved, decide } = useBatchOutbox()
  server.refuse = (body) => ('measured_og' in body ? { status: 422, body: { detail: 'Too high' } } : null)
  change(5, { measured_og: { from: null, to: 9 }, [PH]: { from: null, to: 5.4 } })
  await send(5)
  expect(server.state('mashPh')).toBe(5.4)
  expect(Object.keys(unsaved(5))).toEqual(['measured_og'])
  expect(unsaved(5).measured_og.problem).toContain('Too high')
  await decide(5, 'measured_og', 'there')
  expect(unsaved(5)).toEqual({})
})

it('says so when the batch was deleted, and stops trying', async () => {
  const { change, send, unsaved } = useBatchOutbox()
  server.refuse = () => ({ status: 404, body: { detail: 'Batch not found' } })
  change(5, { measured_og: { from: null, to: 1.05 } })
  await send(5)
  expect(unsaved(5)).toEqual({})
  expect(titles()).toEqual(['Not saved'])
})

/** What stands in front of HoppyBrew answers for it while it restarts (#424). */
describe('with a proxy that answers while the app is away', () => {
  const proxy = (status: number, says: () => unknown) => {
    server.online = true
    specGlobals.fetch = vi.fn(async () => ({
      ok: false, status, statusText: '', json: async () => says(), text: async () => '',
    }))
  }
  const page = () => { throw new SyntaxError('Unexpected token') }
  const waiting = {
    [PH]: { from: null, to: 5.4 },
    measured_og: { from: null, to: 1.052 },
    mash_profile_id: { from: null, to: 2 },
    'inventory_hops/41': { from: { amount: 20 }, to: 30 },
  }

  it.each([[404, page], [403, page], [404, () => ({ message: 'no route' })], [400, () => 'x'], [502, page]] as const)(
    '%s: everything stays on the device, and goes when the app is back',
    async (status, says) => {
      const { change, send, sendAll, unsaved } = useBatchOutbox()
      server.online = false
      change(5, waiting)
      await send(5)
      proxy(status, says)
      await sendAll()
      expect(Object.keys(unsaved(5))).toEqual(Object.keys(waiting))
      expect(Object.values(unsaved(5)).map((one) => one.problem)).toEqual([undefined, undefined, undefined, undefined])
      expect(titles()).toEqual([])

      specGlobals.fetch = vi.fn(server.fetch)
      await sendAll()
      expect(server.state('mashPh')).toBe(5.4)
      expect(server.batch).toMatchObject({ measured_og: 1.052, mash_profile_id: 2 })
    }
  )

  it('keeps them too when only an amount is left to send', async () => {
    const { change, sendAll, unsaved } = useBatchOutbox()
    change(5, { 'inventory_hops/41': waiting['inventory_hops/41'] })
    proxy(404, page)
    await sendAll()
    expect(unsaved(5)['inventory_hops/41']).toMatchObject({ to: 30 })
    expect(titles()).toEqual([])
  })
})
