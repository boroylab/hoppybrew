/** The screen stays on while a brew-day timer counts, where the browser allows it (#213). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref, type EffectScope } from 'vue'
import { useScreenAwake } from '@/composables/useScreenAwake'

const settle = () => new Promise((resolve) => setTimeout(resolve))

let held: { released: boolean; release: () => Promise<void> }[]
let scope: EffectScope
const request = vi.fn(async () => {
  const lock = { released: false, release: async () => { lock.released = true } }
  held.push(lock)
  return lock
})

const offer = (wakeLock: unknown) => Object.defineProperty(navigator, 'wakeLock', { value: wakeLock, configurable: true })

beforeEach(() => {
  held = []
  request.mockClear()
  scope = effectScope()
  offer({ request })
})
afterEach(() => {
  scope.stop()
  Reflect.deleteProperty(navigator, 'wakeLock')
})

describe('useScreenAwake', () => {
  it('asks while it is wanted and lets go after', async () => {
    const wanted = ref(false)
    scope.run(() => useScreenAwake(wanted))
    await settle()
    expect(request).not.toHaveBeenCalled()
    wanted.value = true
    await nextTick()
    await settle()
    expect(held).toHaveLength(1)
    wanted.value = false
    await nextTick()
    await settle()
    expect(held[0]!.released).toBe(true)
  })

  it('asks again when the page comes back into view', async () => {
    scope.run(() => useScreenAwake(ref(true)))
    await settle()
    document.dispatchEvent(new Event('visibilitychange'))
    await settle()
    expect(held).toHaveLength(1)
    held[0]!.released = true // the browser took it back
    document.dispatchEvent(new Event('visibilitychange'))
    await settle()
    expect(held).toHaveLength(2)
  })

  it('lets go when the page is left, also while the browser is still thinking', async () => {
    scope.run(() => useScreenAwake(ref(true)))
    scope.stop()
    await settle()
    expect(held.every((lock) => lock.released)).toBe(true)
  })

  it.each([undefined, { request: async () => Promise.reject(new Error('low battery')) }])(
    'is quiet where the browser does not offer it, or refuses',
    async (wakeLock) => {
      offer(wakeLock)
      expect(() => scope.run(() => useScreenAwake(ref(true)))).not.toThrow()
      await settle()
    }
  )
})
