/**
 * Fermentation readings, split by where they came from (part of
 * `composables/useFermentationSeries`, which re-exports the public names).
 *
 * The chart-data endpoint answers with parallel arrays; these turn them into
 * one time-sorted list per fermenter (`device-<id>`), one per device that was
 * deleted since (`removed-<name>`, #336) plus "Manual" for readings typed in
 * by hand, and pick each source's latest values for the
 * stat cards.
 */
import { num } from './shared'
import { tx } from '@/lib/translate'

export interface ImpossibleValue {
  reading_id: number
  value: number
}

export interface ChartData {
  timestamps: string[]
  gravity: (number | null)[]
  temperature: (number | null)[]
  ph: (number | null)[]
  /** Null without an OG or a gravity that counts. */
  abv: (number | null)[]
  attenuation: (number | null)[]
  device_id?: (number | null)[]
  /** The name of the deleted device a reading belonged to. */
  removed_device?: (string | null)[]
  reading_id?: number[]
  /** Readings sent lying flat: temperature charted, gravity left out. */
  flat_reading_id?: number[]
  /** Hand-read spunding gauge pressure, bar (0074). */
  pressure_bar?: (number | null)[]
  devices?: Record<string, string>
  /** Readings the brewer hid (0075); not in the arrays above. */
  excluded_reading_id?: number[]
  /** Readings dated in the future (#313); not in the arrays above until then. */
  future_reading_id?: number[]
  /** Values that cannot be right (#312), as sent; null in the arrays above. */
  impossible_gravity?: ImpossibleValue[]
  impossible_temperature?: ImpossibleValue[]
  /** Devices set to send SG whose gravities look like degrees Plato. */
  plato_device_id?: number[]
  /** Devices set to send Plato whose first gravities look like SG (#335). */
  sg_device_id?: number[]
  /** Devices whose unit was corrected, but not yet these readings. */
  other_unit_device_id?: number[]
}

export interface SeriesPoint {
  time: number
  gravity: number | null
  temperature: number | null
  ph: number | null
  pressure: number | null
  abv: number | null
  attenuation: number | null
  readingId: number | null
}

export interface ReadingSource {
  /** `device-<id>`, `removed-<name>` or `manual`. */
  key: string
  deviceId: number | null
  name: string
  points: SeriesPoint[]
}

export interface SourceLatest {
  key: string
  name: string
  gravity: number | null
  temperature: number | null
  ph: number | null
  abv: number | null
  attenuation: number | null
  /** When the latest gravity was taken, else the temperature (ms), for the card. */
  time: number | null
  /** When its first and its last attenuation were read (ms). */
  attenuationSpan?: [number, number] | null
}

export const MANUAL_SOURCE_NAME = tx('Manual')

/** Which source a reading belongs to. */
export const sourceKeyOf = (deviceId: number | null | undefined, removedDevice?: string | null) => {
  if (deviceId != null) return `device-${deviceId}`
  return removedDevice ? `removed-${removedDevice}` : 'manual'
}

export const sourceNameOf = (key: string, deviceNames: Record<string, string>) => {
  if (key === 'manual') return MANUAL_SOURCE_NAME
  if (key.startsWith('removed-')) return tx('{0} (deleted)', [key.slice('removed-'.length)])
  const id = key.slice('device-'.length)
  return deviceNames[id] || tx('Device {0}', [id])
}

/** Devices in order of id, then the deleted ones by name, "Manual" last. */
export const compareSources = (a: string, b: string) => {
  const rank = (key: string) => ['device-', 'removed-', 'manual'].findIndex((kind) => key.startsWith(kind))
  if (rank(a) !== rank(b)) return rank(a) - rank(b)
  return rank(a) === 0 ? Number(a.slice(7)) - Number(b.slice(7)) : a.localeCompare(b)
}

/** Split the parallel chart-data arrays into one time-sorted list per source. */
export function groupBySource(data: ChartData | null | undefined): ReadingSource[] {
  if (!data || !Array.isArray(data.timestamps)) return []
  const bySource = new Map<string, ReadingSource>()
  data.timestamps.forEach((stamp, i) => {
    const time = new Date(stamp).getTime()
    if (Number.isNaN(time)) return
    const deviceId = num(data.device_id?.[i] ?? null)
    const key = sourceKeyOf(deviceId, data.removed_device?.[i])
    let source = bySource.get(key)
    if (!source) {
      source = {
        key,
        deviceId,
        name: sourceNameOf(key, data.devices ?? {}),
        points: [],
      }
      bySource.set(key, source)
    }
    source.points.push({
      time,
      gravity: num(data.gravity?.[i]),
      temperature: num(data.temperature?.[i]),
      ph: num(data.ph?.[i]),
      pressure: num(data.pressure_bar?.[i]),
      abv: num(data.abv?.[i]),
      attenuation: num(data.attenuation?.[i]),
      readingId: num(data.reading_id?.[i] ?? null),
    })
  })
  const sources = [...bySource.values()]
  for (const source of sources) source.points.sort((a, b) => a.time - b.time)
  return sources.sort((a, b) => compareSources(a.key, b.key))
}

/** The most recent non-empty value of `metric` in a time-sorted list. */
function lastValue(points: SeriesPoint[], metric: keyof SeriesPoint) {
  for (let i = points.length - 1; i >= 0; i--) {
    const value = points[i][metric]
    if (value != null) return { value: value as number, time: points[i].time }
  }
  return { value: null, time: null }
}

/**
 * Latest value of each metric per source. Per metric, because pH is a
 * hand-taken spot check: the newest iSpindel row has no pH, and that must not
 * blank out the pH measured yesterday.
 */
export function latestPerSource(sources: ReadingSource[]): SourceLatest[] {
  return sources.map((source) => {
    const gravity = lastValue(source.points, 'gravity')
    const temperature = lastValue(source.points, 'temperature')
    const attenuation = lastValue(source.points, 'attenuation')
    const first = source.points.find((p) => p.attenuation != null)
    return {
      key: source.key,
      name: source.name,
      gravity: gravity.value,
      temperature: temperature.value,
      ph: lastValue(source.points, 'ph').value,
      abv: lastValue(source.points, 'abv').value,
      attenuation: attenuation.value,
      time: gravity.time ?? temperature.time,
      attenuationSpan: first && attenuation.time != null ? [first.time, attenuation.time] : null,
    }
  })
}

/**
 * The batch's apparent attenuation so far, across its fermenters: the plain
 * mean of each fermenter's latest attenuation, shown beside one small
 * figure per fermenter. The fermenters of one
 * batch hold the same wort in about the same volume, so a mean is the batch's
 * figure. Hand-taken ("Manual") readings count only when no device has one,
 * so a spot check doesn't count as a third fermenter. Nor does a hydrometer
 * that had stopped before another one started: that one took its place (an
 * empty battery on day 2), and its last figure is that day's.
 */
export function combinedAttenuation(sources: SourceLatest[]): number | null {
  const values = (list: SourceLatest[]) =>
    list.map((s) => s.attenuation).filter((v): v is number => v != null && Number.isFinite(v))
  const all = sources.filter((s) => s.key !== 'manual')
  const replaced = (s: SourceLatest) =>
    all.some((other) => s.attenuationSpan && other.attenuationSpan && s.attenuationSpan[1] < other.attenuationSpan[0])
  const devices = values(all.filter((s) => !replaced(s)))
  const used = devices.length ? devices : values(sources.filter((s) => s.key === 'manual'))
  if (!used.length) return null
  return used.reduce((sum, v) => sum + v, 0) / used.length
}
