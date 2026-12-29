import { onActivated, onBeforeUnmount, onDeactivated, onMounted } from 'vue'

/** As often as the dashboard. */
const EVERY_MS = 5 * 60 * 1000

/**
 * Loads a page's figures again while it stays open, every five minutes and when
 * the phone or the tab comes back after that (#455). Not while the page is out
 * of sight or `wanted` says no; then as soon as it can.
 */
export function useKeepFresh(load: () => unknown, wanted: () => boolean) {
  let loadedAt = Date.now()
  let shown = true
  let timer: ReturnType<typeof setInterval> | undefined

  const check = () => {
    if (!shown || document.hidden || Date.now() - loadedAt < EVERY_MS || !wanted()) return
    loadedAt = Date.now()
    load()
  }

  onMounted(() => {
    timer = setInterval(check, 60 * 1000)
    document.addEventListener('visibilitychange', check)
  })
  onActivated(() => {
    shown = true
    check()
  })
  onDeactivated(() => {
    shown = false
  })
  onBeforeUnmount(() => {
    clearInterval(timer)
    document.removeEventListener('visibilitychange', check)
  })
}
