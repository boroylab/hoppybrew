/**
 * Runs something when it can reach the server again: when the connection
 * returns, when the page comes back into view, and every half minute in
 * between (`every`; 0 for not). Only while the page is in view. Returns how to
 * stop it.
 *
 * `afresh` is true for a new connection: a request that went out over the old
 * one would be waited for in vain.
 */
export const EVERY_MS = 30_000

export function whenConnected(run: (afresh: boolean) => void, every = EVERY_MS): () => void {
  const maybe = (afresh: boolean) => {
    if (navigator.onLine !== false && document.visibilityState === 'visible') run(afresh)
  }
  const back = () => maybe(true)
  const seen = () => maybe(false)
  window.addEventListener('online', back)
  document.addEventListener('visibilitychange', seen)
  const timer = every ? setInterval(seen, every) : undefined
  return () => {
    window.removeEventListener('online', back)
    document.removeEventListener('visibilitychange', seen)
    clearInterval(timer)
  }
}
