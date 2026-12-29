/**
 * The brew day page's state against what is on the server: only what was
 * changed is saved, and what another device did comes in (#66, #212).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, nextTick, type Ref } from 'vue'
import type { BrewDayBatch, BrewDayState } from '@/composables/brewDay'
import { __resetBatchOutbox, useBatchOutbox } from '@/composables/useBatchOutbox'
import { useBatches } from '@/composables/useBatches'
import { useBrewDayState } from '@/composables/useBrewDayState'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useToast } from '@/composables/useToast'
import { batchServer } from '../utils/batchServer'
import { specGlobals } from '../utils/specGlobals'

let hosts: Array<{ unmount: () => void }> = []
let server: ReturnType<typeof batchServer>

/** The brew day opened on this device, with what the server has now. */
function open() {
  // The batch page hands on the batch every part of the app shares.
  const batch = useBatches().currentBatch as Ref<BrewDayBatch>
  batch.value = structuredClone(server.batch)
  let state!: BrewDayState
  const host = mount(defineComponent({
    setup() {
      state = useBrewDayState(() => batch.value).state
      return () => h('div')
    },
  }))
  hosts.push(host)
  return { state, batch, close: () => host.unmount() }
}
/** Past the moment a change is sent. */
const settled = () => vi.advanceTimersByTimeAsync(700)

beforeEach(() => {
  vi.useFakeTimers()
  localStorage.clear()
  __resetBatchOutbox()
  useToast().clear()
  specGlobals.clearNuxtState?.()
  server = batchServer({ id: 9, brew_day_state: { mashPh: 5.3 } })
  specGlobals.fetch = vi.fn(server.fetch)
})
afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  vi.useRealTimers()
  vi.restoreAllMocks()
  localStorage.clear()
})

it('saves only what was changed, once, 600 ms after the last change', async () => {
  const { state } = open()
  expect(state.mashPh).toBe(5.3)
  state.init.heatWater = true
  await nextTick()
  await vi.advanceTimersByTimeAsync(300)
  state.cleaning.kettle = true
  await nextTick()
  await vi.advanceTimersByTimeAsync(599)
  expect(server.saves).toEqual([])
  await vi.advanceTimersByTimeAsync(1)
  const changed = { init: { heatWater: true }, cleaning: { kettle: true } }
  expect(server.saves).toEqual([
    {
      brew_day_state: changed,
      base: { brew_day_state: { init: { heatWater: null }, cleaning: { kettle: null } } },
    },
  ])
  expect(server.batch.brew_day_state).toEqual({ mashPh: 5.3, ...changed })
})

it('sends the last change of a page that is left at once', async () => {
  const { state, close } = open()
  state.chillPitched = true
  await nextTick()
  close()
  await settled()
  expect(server.state('chillPitched')).toBe(true)
})

it('starts the boil timer without a connection and still has it after a reload', async () => {
  server.online = false
  const first = open()
  first.state.boilStartedAt = '2026-12-26T09:30:00.000Z'
  await nextTick()
  await settled()
  first.close()

  __resetBatchOutbox()
  const second = open()
  expect(second.state.boilStartedAt).toBe('2026-12-26T09:30:00.000Z')
  expect(server.state('boilStartedAt')).toBeUndefined()

  server.online = true
  await useBatchOutbox().sendAll()
  expect(server.state('boilStartedAt')).toBe('2026-12-26T09:30:00.000Z')
  expect(second.state.boilStartedAt).toBe('2026-12-26T09:30:00.000Z')
})

describe('with another device', () => {
  it('neither device undoes the other', async () => {
    const { state } = open()
    server.elsewhere({ brew_day_state: { init: { grindGrains: true }, mashStartedAt: '2026-12-26T09:00:00.000Z' } })
    state.init.heatWater = true
    await nextTick()
    await settled()
    expect(server.state('init/grindGrains')).toBe(true)
    expect(server.state('init/heatWater')).toBe(true)
    // And this page now shows it too.
    expect(state.init.grindGrains).toBe(true)
    expect(state.mashStartedAt).toBe('2026-12-26T09:00:00.000Z')
  })

  it('picks up what it did within half a minute, with nothing touched here', async () => {
    const { state } = open()
    server.elsewhere({ brew_day_state: { mashPh: null, chillTemp: 22 } })
    await vi.advanceTimersByTimeAsync(30_000)
    expect(state.chillTemp).toBe(22)
    expect(state.mashPh).toBeNull()
    expect(server.saves).toEqual([])
  })

  it('keeps what is typed here on screen while it is asked about', async () => {
    const { state } = open()
    server.elsewhere({ brew_day_state: { mashPh: 5.4 } })
    state.mashPh = 5.5
    await nextTick()
    await settled()
    expect(state.mashPh).toBe(5.5)
    expect(server.state('mashPh')).toBe(5.4)
    await useBatchOutbox().decide(9, 'brew_day_state/mashPh', 'there')
    await nextTick()
    expect(state.mashPh).toBe(5.4)
  })

  it('does not show an older answer over a newer one', async () => {
    const { state, batch } = open()
    const old = structuredClone(server.batch)
    state.mashPh = 5.5
    await nextTick()
    await settled()
    batch.value = old
    await nextTick()
    expect(state.mashPh).toBe(5.5)
    expect(server.saves).toHaveLength(1)
  })
})

it('another batch in the same page saves what was typed into the first one', async () => {
  const { state, batch } = open()
  state.mashPh = 5.6
  batch.value = { id: 10, brew_day_state: { mashPh: 5.1 } }
  await nextTick()
  expect(state.mashPh).toBe(5.1)
  await settled()
  expect(server.saves.map((body) => body.brew_day_state)).toEqual([{ mashPh: 5.6 }])
})

it('a viewer may look around; nothing is kept or sent', async () => {
  useCurrentUser().user.value = { id: 3, role: 'viewer' } as never
  const { state } = open()
  state.init.heatWater = true
  await nextTick()
  await settled()
  expect(server.saves).toEqual([])
  expect(localStorage.length).toBe(0)
  useCurrentUser().user.value = null
})
