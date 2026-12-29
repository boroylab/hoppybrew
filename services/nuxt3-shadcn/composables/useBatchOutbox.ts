/**
 * Saves what is entered during a brew day, also when the connection drops
 * (#211) and when another device has the same batch open (#212).
 *
 *     const { change, send, unsaved } = useBatchOutbox()
 *     change(batch.id, { measured_og: { from: null, to: 1.05 } })
 *     await send(batch.id)
 *
 * A change is first kept on this device (`lib/unsavedChanges.ts`) and then
 * sent, only that field, with what the batch had before. It stays until the
 * server has it. `plugins/batchOutbox.client.ts` sends what waits when the app
 * opens or the connection comes back, on any page.
 *
 * What is chosen while planning goes the same way (#352), with one difference:
 * nothing waits for a decision. A choice the server refused, or that another
 * device made differently, goes back to the saved one, and a message says so.
 * An amount of an ingredient has a request of its own, so it is a part by itself;
 * its `from` is what the server checks (`IngredientAmountBase`).
 *
 * The state is shared: every caller sees the same.
 */
import { computed, ref, shallowRef } from 'vue'
import { ApiError, GIVE_UP_MS, maySendAgain } from '@/composables/useApi'
import type { IngredientAmountBase } from '@/composables/batches/types'
import { useBatches, type Batch } from '@/composables/useBatches'
import { createSaveQueue } from '@/composables/saveQueue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useToast } from '@/composables/useToast'
import { flatten, nest, sameValue } from '@/lib/changes'
import { journalOwner } from '@/lib/journal/waiting'
import { isPlannedChoice, plannedAmount, PLANNED_CHOICES, plannedIn, plannedName } from '@/lib/plannedChoices'
import { tx } from '@/lib/translate'
import {
  isUndecided,
  noteAnswer,
  noteChange,
  noteSent,
  readUnsaved,
  unsavedBatches,
  writeUnsaved,
  type NewChange,
  type UnsavedChanges,
} from '@/lib/unsavedChanges'

/** The brew day's own state is one column; its fields are under this. */
export const BREW_DAY_PATH = 'brew_day_state/'

/** Longer than this without an answer, and the page says it is not saved yet. */
const SLOW_MS = 3_000

type BatchId = number | string

/** What goes in one request, in this order: a refusal holds up nothing else. */
const PARTS = ['brew day', 'figures', ...Object.keys(PLANNED_CHOICES)]
const partOf = (path: string) =>
  path.startsWith(BREW_DAY_PATH) ? 'brew day'
    : path === 'water_profile_id' ? 'target_water_profile_id' // one choice, in two columns
    : isPlannedChoice(path) ? path : 'figures'

const all = shallowRef<Record<string, UnsavedChanges>>({})
const newest = shallowRef<Record<string, Batch>>({})
const late = ref<Record<string, boolean>>({})
const kept = ref(true)
let owner: number | null = null
let enqueue = createSaveQueue()
let underWay: AbortController | null = null

/** Test-only: module state outlives a single spec otherwise. */
export const __resetBatchOutbox = () => {
  all.value = {}
  newest.value = {}
  late.value = {}
  kept.value = true
  owner = null
  enqueue = createSaveQueue()
}

export function useBatchOutbox() {
  const { saveBatchChanges, sendIngredientAmount, reloadOne, adoptSaved } = useBatches()
  const { user } = useCurrentUser()
  const toast = useToast()
  whose()

  /** Whose changes: the signed-in person's, or the last one's without a connection. */
  function whose(): number {
    const now = user.value?.id ?? journalOwner() ?? 0
    if (now !== owner) {
      owner = now
      newest.value = {}
      all.value = Object.fromEntries(unsavedBatches(now).map((id) => [id, readUnsaved(now, id)]))
    }
    return now
  }

  /** Change what waits for a batch. Read first: another tab may have changed it. */
  function edit(id: string, how: (changes: UnsavedChanges) => void) {
    const mine = whose()
    const changes = readUnsaved(mine, id)
    how(changes)
    kept.value = writeUnsaved(mine, id, changes)
    const { [id]: _, ...others } = all.value
    all.value = Object.keys(changes).length ? { ...others, [id]: changes } : others
  }

  /** Keep these changes on this device. `send` them when the typing stops. */
  const change = (id: BatchId, fields: Record<string, NewChange>) =>
    edit(String(id), (changes) => {
      for (const [path, one] of Object.entries(fields)) noteChange(changes, path, one)
    })

  /** One request; whether to go on. */
  async function sendPart(id: string, part: string): Promise<boolean> {
    const mine = whose()
    const sending = Object.fromEntries(
      Object.entries(readUnsaved(mine, id)).filter(
        ([path, one]) => partOf(path) === part && !isUndecided(one)
      )
    )
    const paths = Object.keys(sending)
    if (!paths.length) return true
    edit(id, (changes) => noteSent(changes, paths))
    const values = Object.fromEntries(paths.map((path) => [path, sending[path].to ?? null]))
    const base = Object.fromEntries(
      paths.filter((path) => 'from' in sending[path]).map((path) => [path, sending[path].from ?? null])
    )
    const { phase } = sending[paths[0]]
    const amount = plannedAmount(part)
    underWay = new AbortController()
    const giveUp = setTimeout(() => underWay?.abort(), GIVE_UP_MS)
    const slow = setTimeout(() => (late.value[id] = true), SLOW_MS)
    try {
      const answer = amount
        ? await sendIngredientAmount(id, amount.kind, amount.id, values[part] as number, base[part] as IngredientAmountBase, underWay.signal)
        : await saveBatchChanges(id, { ...nest(values), base: { ...nest(base), ...(phase && { status: phase }) } }, underWay.signal)
      if (whose() !== mine) return false
      if (amount) settleAmount(id, part, values[part], answer)
      else settle(id, values, answer)
      return true
    } catch (error) {
      if (whose() !== mine) return false
      if (!(error instanceof ApiError) || maySendAgain(error)) {
        late.value[id] = true
        return false
      }
      if (amount) return amountRefused(id, part, error)
      if (error.status === 404) {
        edit(id, (changes) => Object.keys(changes).forEach((path) => delete changes[path]))
        toast.warning(tx('The batch you entered it for was deleted.'), { title: tx('Not saved') })
        return false
      }
      edit(id, (changes) => {
        for (const path of paths) {
          if (isPlannedChoice(path)) delete changes[path]
          else if (changes[path]) changes[path].problem = error.message
        }
      })
      if (isPlannedChoice(part)) toast.error(error.message, { title: tx('{0}: not saved', [plannedName(part)]) })
      return true
    } finally {
      clearTimeout(giveUp)
      clearTimeout(slow)
    }
  }

  /** The server has the amount. What was typed since goes on from there. */
  function settleAmount(id: string, path: string, saved: unknown, answer: Batch) {
    edit(id, (changes) => {
      const change = changes[path]
      if (!change) return
      if (sameValue(change.to, saved)) delete changes[path]
      else {
        change.from = { ...(change.from as IngredientAmountBase), amount: saved as number }
        delete change.sent
      }
    })
    adoptSaved(id, answer)
  }

  /** Changed there too, scaled, brewed, or the row is gone: the saved amount is shown again. */
  async function amountRefused(id: string, path: string, error: ApiError): Promise<boolean> {
    // Unless the amount there is one this device sent without hearing back.
    let again = false
    edit(id, (changes) => {
      const change = changes[path]
      const earlier = error.status === 409 ? change?.sent?.slice(0, -1) : undefined
      if (earlier?.length) {
        change.from = { ...(change.from as IngredientAmountBase), amount: earlier.pop() as number }
        change.sent = earlier
        again = true
      } else delete changes[path]
    })
    if (again) return sendPart(id, path)
    toast.error(error.message, { title: tx('{0}: not saved', [plannedName(path)]) })
    await reloadOne(id, { onlyNewer: true })
    return true
  }

  function settle(id: string, sent: Record<string, unknown>, answer: Batch) {
    const has = flatten({ ...answer })
    let conflicts: string[] = []
    let movedOn = false
    edit(id, (changes) => {
      conflicts = noteAnswer(changes, sent, (path) => {
        // One choice, whole: a set of figures too.
        if (isPlannedChoice(path)) return plannedIn(answer, path)
        const column = path.split('/')[0]
        return column in answer ? has[path] : sent[path]
      })
      movedOn = conflicts.some((path) => changes[path].phase && changes[path].phase !== answer.status)
      for (const path of conflicts) if (isPlannedChoice(path)) delete changes[path]
    })
    if (answer.brew_day_state !== undefined) newest.value = { ...newest.value, [id]: answer }
    // The brew day's own state changes with every tick, and the page around it
    // need not be drawn again for that.
    if (!Object.keys(sent).every((path) => path.startsWith(BREW_DAY_PATH))) adoptSaved(id, answer)
    const planned = conflicts.filter(isPlannedChoice)
    if (planned.length && movedOn) {
      toast.warning(tx('The batch has gone on to another phase since you chose it, so it keeps what it had. Choose again if you want yours.'), {
        title: tx('{0}: not saved', [[...new Set(planned.map(plannedName))].join(', ')]),
      })
    } else if (planned.length) {
      toast.warning(tx('What the other device saved is kept. Choose again if you want yours.'), {
        title: tx('{0}: changed on another device too', [[...new Set(planned.map(plannedName))].join(', ')]),
      })
    }
    if (conflicts.length > planned.length) {
      toast.warning(tx('Open the brew day and choose which one to keep.'), {
        title: tx('Changed on another device too'),
      })
    }
  }

  async function run(id: string) {
    // As stored: another tab may have sent it already.
    edit(id, () => {})
    if (navigator.onLine === false) {
      late.value[id] = true
      return
    }
    // Twice: what changed while it was being sent, and a value this device
    // had sent before without hearing back.
    for (let round = 0; round < 2; round++) {
      const amounts = Object.keys(readUnsaved(whose(), id)).filter(plannedAmount)
      for (const part of [...PARTS, ...amounts]) if (!(await sendPart(id, part))) return
    }
    delete late.value[id]
  }

  /** Send what waits for a batch. One request at a time; never rejects. */
  const send = (id: BatchId): Promise<void> => {
    if (!Object.keys(unsaved(id)).length) return Promise.resolve()
    return enqueue(() => run(String(id)))
  }

  /** Send everything that waits. `afresh`: a request over the old connection is given up. */
  async function sendAll(afresh = false) {
    whose()
    if (afresh) underWay?.abort()
    await Promise.all(Object.keys(all.value).map(send))
  }

  /** The brewer chose: what is typed here, or what the other device saved. */
  async function decide(id: BatchId, path: string, keep: 'here' | 'there') {
    edit(String(id), (changes) => {
      // A spill is the litres and the step.
      for (const one of path === 'spilled_volume_l' ? [path, 'spilled_step'] : [path]) {
        const mine = changes[one]
        if (!mine) continue
        if (keep === 'there') delete changes[one]
        else {
          if ('theirs' in mine) mine.from = mine.theirs
          delete mine.theirs
          delete mine.problem
        }
      }
    })
    await send(id)
  }

  const unsaved = (id: BatchId | null | undefined): UnsavedChanges => all.value[String(id)] ?? {}

  return {
    /** What of a batch is not saved yet, by path. */
    unsaved,
    /** The last try for a batch got no answer, or is taking long. */
    delayed: (id: BatchId | null | undefined): boolean => !!late.value[String(id)],
    /** False: this browser forgets it when the page closes. */
    kept,
    /** Anything waiting for the connection, of any batch. */
    waiting: computed(() =>
      Object.values(all.value).some((changes) => Object.values(changes).some((one) => !isUndecided(one)))
    ),
    /** The batch as the last answer had it. */
    newest: (id: BatchId | null | undefined): Batch | undefined => newest.value[String(id)],
    change,
    send,
    sendAll,
    decide,
  }
}
