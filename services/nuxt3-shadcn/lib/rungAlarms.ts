/**
 * Which brew-day alarms have rung on this device (#425).
 *
 * Not saved with the batch: then a computer upstairs that rang kept the phone
 * beside the kettle silent, and a missed addition cannot be put right. Kept
 * through a reload, and shared by the tabs of one browser.
 *
 * `run` is the start of the timer the alarm belongs to, so a timer that was
 * reset and started again, here or on another device, rings again.
 */
const KEY = 'hoppybrew-rung-alarms'
/** Long past the last moment an alarm of a timer can still ring. */
const KEEP_MS = 7 * 86_400_000

/** Where nothing can be stored: until the page closes. */
const here = new Map<string, string>()

function stored(): Record<string, string> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    return value && typeof value === 'object' ? (value as Record<string, string>) : {}
  } catch {
    return {}
  }
}

const nameOf = (batchId: number | string, key: string) => `${batchId}/${key}`

export function hasRung(batchId: number | string, key: string, run: string): boolean {
  const name = nameOf(batchId, key)
  return here.get(name) === run || stored()[name] === run
}

export function noteRung(batchId: number | string, key: string, run: string): void {
  const name = nameOf(batchId, key)
  const young = Object.entries(stored()).filter(([, one]) => Date.now() - Date.parse(String(one).split(' ')[0]) < KEEP_MS)
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...Object.fromEntries(young), [name]: run }))
  } catch {
    here.set(name, run)
  }
}
