/**
 * The brew day's saved state (`brew_day_state`): what this page changes, and
 * what another device did (#66, #211, #212).
 *
 * Extracted from BrewDayWorkflow.vue. The workflow calls this once in its own
 * setup, so the state outlives the phase cards: collapsing a card unmounts
 * its contents, never the state they show.
 *
 * The phase cards write into `state`. Each change is found by comparing with
 * what the page showed before, kept on this device at once and sent when the
 * typing stops (`useBatchOutbox`): only the fields that were changed, so two
 * devices on one brew day do not undo each other. What the server has comes
 * back into `state` with every save and every half minute; a change of this
 * device that is still waiting stays on top of it.
 */
import { onScopeDispose, reactive, watch } from 'vue'
import { BREW_DAY_PATH, useBatchOutbox } from '@/composables/useBatchOutbox'
import { useBatches } from '@/composables/useBatches'
import { useCurrentUser } from '@/composables/useCurrentUser'
import {
  restoreBrewDayState,
  type BrewDayBatch,
  type BrewDayBatchSource,
  type BrewDayState,
} from '@/composables/brewDay'
import { changedAt, flatten, nest, sameValue } from '@/lib/changes'
import { whenConnected } from '@/lib/whenConnected'

/** How long the state must sit still before it is saved. */
export const BREW_DAY_SAVE_DEBOUNCE_MS = 600

/** Notes of the app itself. The last one goes in; nobody is asked about them. */
const isNote = (path: string) => /^((alarmsFired|volumesRecordedAt)\/|alarmLanguage$)/.test(path)

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null

/** Make `into` say what `from` says, touching only what differs. */
function follow(into: Record<string, unknown>, from: Record<string, unknown>) {
  for (const key of new Set([...Object.keys(into), ...Object.keys(from)])) {
    const old = into[key]
    const value = from[key]
    if (isObject(old)) follow(old, isObject(value) ? value : {})
    else if (!sameValue(old, value)) into[key] = value ?? (typeof old === 'boolean' ? false : null)
  }
}

export function useBrewDayState(batch: BrewDayBatchSource) {
  const outbox = useBatchOutbox()
  const { reloadOne } = useBatches()
  const { readOnly } = useCurrentUser()

  /** What the server has, as far as this page knows, by path. */
  let known: Record<string, unknown> = {}
  let knownAt = -1
  let shownId: string | null = null
  /** What `state` was when it was last looked at. */
  let last: Record<string, unknown> = {}
  let timer: ReturnType<typeof setTimeout> | null = null

  /** The newer of the batch on the page and the answer to the last save. */
  function newest(): BrewDayBatch {
    const shown = batch() ?? {}
    const answered = outbox.newest(shown.id)
    return answered && changedAt(answered) >= changedAt(shown) ? answered : shown
  }

  /** What the server has, with what waits on this device on top. */
  function merged(): Record<string, unknown> {
    const waiting = Object.entries(outbox.unsaved(shownId))
      .filter(([path]) => path.startsWith(BREW_DAY_PATH))
      .map(([path, change]) => [path.slice(BREW_DAY_PATH.length), change.to])
    return { ...known, ...Object.fromEntries(waiting) }
  }

  function learn() {
    const now = newest()
    const id = batch()?.id == null ? null : String(batch()?.id)
    if (id !== shownId) knownAt = -1
    shownId = id
    // An answer that was overtaken by a later one says nothing new.
    if (changedAt(now) < knownAt) return
    knownAt = changedAt(now)
    known = flatten(now.brew_day_state)
  }

  learn()
  const state = reactive<BrewDayState>(restoreBrewDayState(nest(merged())))
  last = flatten(state)

  function sendNow() {
    if (timer) clearTimeout(timer)
    timer = null
    if (shownId !== null) outbox.send(shownId)
  }

  /** Find what the brewer changed, and keep it on this device. */
  function collect() {
    const now = flatten(state)
    const changed = [...new Set([...Object.keys(last), ...Object.keys(now)])].filter(
      (path) => !sameValue(now[path], last[path])
    )
    last = now
    // A viewer's boxes are off (`BrewDayWorkflow`); the server takes none.
    if (!changed.length || shownId === null || readOnly.value) return
    outbox.change(
      shownId,
      Object.fromEntries(
        changed.map((path) => [
          BREW_DAY_PATH + path,
          { to: now[path] ?? null, ...(isNote(path) ? {} : { from: known[path] ?? null }) },
        ])
      )
    )
    if (timer) clearTimeout(timer)
    timer = setTimeout(sendNow, BREW_DAY_SAVE_DEBOUNCE_MS)
  }
  watch(state, collect, { deep: true })

  /** Take in what the server has now. */
  function adopt() {
    // First what was typed in this moment, so it is not taken for the server's.
    collect()
    const another = String(batch()?.id ?? '') !== (shownId ?? '')
    if (another && timer) sendNow()
    learn()
    const flat = merged()
    const target = restoreBrewDayState(nest(flat)) as unknown as Record<string, unknown>
    if (!another) {
      // A box emptied here stays empty; its usual value is for the next visit.
      for (const [key, value] of Object.entries(state)) if (value === null && flat[key] == null) target[key] = null
    }
    follow(state as unknown as Record<string, unknown>, target)
    last = flatten(state)
  }
  watch([batch, () => outbox.newest(batch()?.id), () => outbox.unsaved(batch()?.id)], adopt)

  const stopLooking = whenConnected(() => {
    if (shownId !== null) reloadOne(shownId, { onlyNewer: true })
  })

  // Leaving the page is not a reason to lose the last thing typed on it.
  onScopeDispose(() => {
    stopLooking()
    collect()
    if (timer) sendNow()
  })

  return { state }
}
