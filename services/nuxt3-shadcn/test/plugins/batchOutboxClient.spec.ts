/** The plugin that sends what a brew day still has on this device (#211). */
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

const sendAll = vi.hoisted(() => vi.fn())
const user = ref<{ id: number } | null>(null)
const loaded = ref(false)
const session = ref('unknown')
vi.mock('~/composables/useCurrentUser', () => ({ useCurrentUser: () => ({ user, loaded, session }) }))
vi.mock('~/composables/useBatchOutbox', () => ({ useBatchOutbox: () => ({ sendAll }) }))

beforeEach(() => {
  sendAll.mockReset()
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
})
afterEach(() => vi.useRealTimers())

it('sends when it is known who is there, over a new connection, and every half minute', async () => {
  const { default: plugin } = await import('@/plugins/batchOutbox.client')
  ;(plugin as any)()
  expect(sendAll).not.toHaveBeenCalled()
  user.value = { id: 7 }
  loaded.value = true
  await flushPromises()
  expect(sendAll).toHaveBeenLastCalledWith(false)
  window.dispatchEvent(new Event('online'))
  expect(sendAll).toHaveBeenLastCalledWith(true)
  vi.advanceTimersByTime(30_000)
  expect(sendAll).toHaveBeenCalledTimes(3)
  session.value = 'signed-out'
  vi.advanceTimersByTime(30_000)
  expect(sendAll).toHaveBeenCalledTimes(3)
})
