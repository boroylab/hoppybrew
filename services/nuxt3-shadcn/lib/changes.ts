/**
 * What the brewer changed, and what was there before (#211, #212, #235, #284).
 *
 * A page that saves sends its changes with `base`: the same fields as they
 * were when it loaded them. The server keeps what somebody else changed since
 * then (`modules/field_merge.py`, whose rules these are too), so a page that
 * was left open no longer writes old values back.
 */

import { tx } from '@/lib/translate'

type Fields = Record<string, unknown>

const isObject = (value: unknown): value is Fields =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

const isNothing = (value: unknown) =>
  value === null || value === undefined || value === false || value === '' ||
  (Array.isArray(value) && !value.length)

/** The server gives the keys of an object back in an order of its own. */
const asText = (value: unknown) =>
  JSON.stringify(value, (_key, part) => (isObject(part) ? Object.fromEntries(Object.entries(part).sort()) : part))

/** Equal, or both nothing: null, an empty text and an unticked box. Not 0. */
export const sameValue = (one: unknown, other: unknown): boolean =>
  (isNothing(one) && isNothing(other)) || asText(one) === asText(other)

/**
 * The body of a save: of `now`, the fields that differ from what was loaded,
 * and in `base` what was loaded for them. `null` when nothing was changed.
 */
export function changesFrom<T extends object>(
  loaded: object | null | undefined, now: T
): (Partial<T> & { base: Fields }) | null {
  const before = (loaded ?? {}) as Fields
  const changed = Object.entries(now).filter(([key, value]) => !sameValue(value, before[key]))
  if (!changed.length) return null
  return {
    ...(Object.fromEntries(changed) as Partial<T>),
    base: Object.fromEntries(changed.map(([key]) => [key, before[key] ?? null])),
  }
}

/**
 * Of a form, only what differs from what it was filled in with (`before`, a copy).
 * For an endpoint that leaves alone what is not sent: a dialog that stood open, or
 * a list read this morning, then does not write old values over somebody else's.
 */
export const onlyChanged = <T extends object>(before: object | null | undefined, now: T): Partial<T> =>
  Object.fromEntries(
    Object.entries(now).filter(([key, value]) => !sameValue(value, (before as Fields | null | undefined)?.[key]))
  ) as Partial<T>

/** The fields the answer has another value for than was sent: changed elsewhere too. */
export const changedElsewhere = (sent: object, answer: object): string[] =>
  Object.entries(sent)
    .filter(([key, value]) => key !== 'base' && key in answer && !sameValue(value, (answer as Fields)[key]))
    .map(([key]) => key)

/**
 * A form that stayed open while somebody else saved: put the newer values into
 * the boxes nobody touched. `shown` is what the boxes were filled with, `newer`
 * the same made from the batch as it is now. Returns the boxes with something
 * else in them than either: typed here, and changed there too.
 */
export function takeNewer(form: object, shown: object, newer: object): string[] {
  const [boxes, before] = [form as Fields, shown as Fields]
  return Object.entries(newer)
    .filter(([key, value]) => {
      if (sameValue(value, before[key]) || sameValue(value, boxes[key])) return false
      if (!sameValue(boxes[key], before[key])) return true
      boxes[key] = value
      return false
    })
    .map(([key]) => key)
}

/** What a form says then. `figures`: "Measured OG 1.048". */
export const changedElsewhereText = (figures: string[]) =>
  tx('Changed on another device after you opened this: {0}. What you typed is still here: save to use yours instead.', [
    figures.join(', '),
  ])

/** When a row was last changed, to tell two answers apart. */
export const changedAt = (row: { updated_at?: string | null } | null | undefined): number =>
  Date.parse(row?.updated_at ?? '') || 0

/** `{ init: { heatWater: true } }` as `{ 'init/heatWater': true }`. */
export function flatten(value: unknown, path = ''): Fields {
  if (!isObject(value)) return path ? { [path]: value } : {}
  return Object.assign({}, ...Object.entries(value).map(([key, part]) => flatten(part, path ? `${path}/${key}` : key)))
}

/** The way back. */
export function nest(flat: Fields): Fields {
  const whole: Fields = {}
  for (const [path, value] of Object.entries(flat)) {
    const keys = path.split('/')
    const last = keys.pop()!
    let part = whole
    for (const key of keys) part = (isObject(part[key]) ? part[key] : (part[key] = {})) as Fields
    part[last] = value
  }
  return whole
}
