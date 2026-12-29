/**
 * Signing out. The session is a cookie that only the server can remove, so a
 * sign-out that it did not hear of is kept here and asked for again: when the
 * connection returns (`plugins/auth.client.ts`), and before anything asks who
 * is signed in (`useCurrentUser`).
 */
import { ref } from 'vue'
import { CSRF_HEADER } from './authFetch'

const KEY = 'hoppybrew-sign-out-due'
const WAIT_MS = 5000

/** Where localStorage is switched off: known until the page closes. */
let held = false

/** Read each time: another tab may have signed out, finished it, or signed in since. */
const isDue = (): boolean => {
  try {
    return held || localStorage.getItem(KEY) !== null
  } catch {
    return held
  }
}

/** Signed out here, and the server has not confirmed it yet. */
export const signOutDue = ref(isDue())

export function noteSignOut(due: boolean): void {
  signOutDue.value = due
  held = false
  try {
    if (due) localStorage.setItem(KEY, '1')
    else localStorage.removeItem(KEY)
  } catch {
    held = due
  }
}

let asking: Promise<boolean> | null = null

async function ask(url: string): Promise<boolean> {
  try {
    const answer = await fetch(url, {
      method: 'POST',
      headers: { [CSRF_HEADER]: '1' },
      signal: AbortSignal.timeout(WAIT_MS),
    })
    if (!answer.ok) return false
    noteSignOut(false)
    return true
  } catch {
    return false
  }
}

/** Ask the server for a sign-out that is due; whether none is due any more. */
export function finishSignOut(url: string): Promise<boolean> {
  signOutDue.value = isDue()
  if (!signOutDue.value) return Promise.resolve(true)
  asking ??= ask(url).finally(() => (asking = null))
  return asking
}
