/**
 * Keeps the phone's screen on while `wanted` is true (#213): a locked screen
 * pauses the page, and with it the sound of its alarms.
 *
 * Only a hint to the browser. Over http it is not offered at all, and with a
 * low battery it may be refused; neither is an error. The browser takes it
 * back when the page goes out of view, so it is asked for again on return.
 */
import { onScopeDispose, watch, type Ref } from 'vue'

export function useScreenAwake(wanted: Readonly<Ref<boolean>>) {
  let lock: WakeLockSentinel | null = null
  let asking = false
  let stopped = false

  async function letGo() {
    const held = lock
    lock = null
    await held?.release().catch((): undefined => undefined)
  }

  async function update() {
    if (!wanted.value) return letGo()
    if (asking || (lock && !lock.released) || document.visibilityState !== 'visible') return
    asking = true
    try {
      lock = (await navigator.wakeLock?.request('screen')) ?? null
    } catch {
      lock = null
    }
    asking = false
    // Reset, or left the page, while the browser was thinking.
    if (!wanted.value || stopped) await letGo()
  }

  watch(wanted, update, { immediate: true })
  document.addEventListener('visibilitychange', update)
  onScopeDispose(() => {
    stopped = true
    document.removeEventListener('visibilitychange', update)
    letGo()
  })
}
