/**
 * What was changed on a batch and is not on the server yet, kept on this
 * device until it is (#211). No network here: `useBatchOutbox` sends it.
 *
 * One change per field, by its path: `measured_og`, or
 * `brew_day_state/init/heatWater`. localStorage, not the Tasting Journal's
 * database: these are a few short values, and they must be stored before a
 * phone closes the page in the next moment.
 */
import { sameValue } from './changes'

export interface UnsavedChange {
  to: unknown
  /** What the batch had before. Left out: goes in whatever it has by now. */
  from?: unknown
  /** A choice of the plan: the phase the batch was in when it was made. */
  phase?: string
  /** Sent with no answer: the server may have any of these. */
  sent?: unknown[]
  /** Somebody else changed it too, to this. The brewer decides. */
  theirs?: unknown
  /** Why the server refused it. The brewer decides. */
  problem?: string
}
export type NewChange = Pick<UnsavedChange, 'to' | 'from' | 'phase'>
export type UnsavedChanges = Record<string, UnsavedChange>

const PREFIX = 'hoppybrew-unsaved'
const keyOf = (owner: number, batch: string) => `${PREFIX}-${owner}-${batch}`

/** Where localStorage is switched off or full: kept until the page closes. */
const memory = new Map<string, UnsavedChanges>()

export function readUnsaved(owner: number, batch: string): UnsavedChanges {
  const key = keyOf(owner, batch)
  const held = memory.get(key)
  if (held) return { ...held }
  try {
    const value: unknown = JSON.parse(localStorage.getItem(key) ?? '{}')
    return value && typeof value === 'object' ? (value as UnsavedChanges) : {}
  } catch {
    return {}
  }
}

/** Whether it will survive closing the page. */
export function writeUnsaved(owner: number, batch: string, changes: UnsavedChanges): boolean {
  const key = keyOf(owner, batch)
  const nothing = !Object.keys(changes).length
  try {
    if (nothing) localStorage.removeItem(key)
    else localStorage.setItem(key, JSON.stringify(changes))
    memory.delete(key)
    return true
  } catch {
    if (nothing) memory.delete(key)
    else memory.set(key, changes)
    return nothing
  }
}

/** The batches of this account with something unsaved. */
export function unsavedBatches(owner: number): string[] {
  const start = keyOf(owner, '')
  let stored: string[] = []
  try {
    stored = Object.keys(localStorage)
  } catch {
    // Switched off: only what is in memory.
  }
  return [...new Set([...stored, ...memory.keys()])].filter((key) => key.startsWith(start)).map((key) => key.slice(start.length))
}

/** Waits for the brewer, not for a connection. */
export const isUndecided = (change: UnsavedChange) => 'theirs' in change || !!change.problem

/** Take a new change in, on top of what waits for the same field. */
export function noteChange(changes: UnsavedChanges, path: string, { to, from, phase }: NewChange): void {
  const before = changes[path]
  if (!before) {
    changes[path] = { to, ...(from !== undefined && { from }), ...(phase !== undefined && { phase }) }
  } else if ('theirs' in before && sameValue(to, before.theirs)) {
    // Typed what the other device has: nothing left to choose.
    delete changes[path]
  } else if (!before.sent && 'from' in before && !isUndecided(before) && sameValue(to, before.from)) {
    // Changed back before anything was sent.
    delete changes[path]
  } else {
    before.to = to
    if (phase !== undefined) before.phase = phase
    delete before.problem
  }
}

/** It is on its way. */
export function noteSent(changes: UnsavedChanges, paths: string[]): void {
  for (const path of paths) changes[path].sent = [...(changes[path].sent ?? []), changes[path].to]
}

/**
 * The server answered with what it has now. Resolves to the paths that turned
 * out to be changed elsewhere too.
 */
export function noteAnswer(changes: UnsavedChanges, sent: Record<string, unknown>, has: (path: string) => unknown): string[] {
  const conflicts: string[] = []
  for (const [path, value] of Object.entries(sent)) {
    const change = changes[path]
    if (!change) continue
    const theirs = 'from' in change ? has(path) : value
    const earlier = (change.sent ?? []).some((one) => sameValue(one, theirs))
    if (sameValue(change.to, theirs)) {
      delete changes[path]
    } else if (sameValue(theirs, value) || earlier) {
      // It has what this device sent, and that was changed again since.
      if ('from' in change) change.from = theirs ?? null
      delete change.sent
    } else {
      change.theirs = theirs ?? null
      delete change.sent
      conflicts.push(path)
    }
  }
  return conflicts
}
