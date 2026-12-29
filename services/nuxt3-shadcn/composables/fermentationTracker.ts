/**
 * Plain helpers behind the fermentation tracker (`FermentationTracker.vue`):
 * the devices' "last reported" line, the chart's light/dark theme, the metric
 * toggles and their swatches, the per-fermenter reading counts, and the
 * reading form's empty state, edit state and request body.
 *
 * Moved out of the component (#66) unchanged; no state lives here, so each
 * piece can be tested on its own.
 */
import { toLocalInput } from '@/composables/batchAnnotations'
import { compareSources, sourceKeyOf, sourceNameOf } from '@/composables/fermentationSeries/sources'
import {
  METRIC_COLORS,
  METRIC_COLORS_DARK,
  TARGET_COLORS,
  TARGET_COLORS_DARK,
  type ChartToggleKey,
} from '@/composables/useFermentationSeries'
import type { Device } from '@/composables/useDevices'
import { chartAxisColours, CHART_BACKGROUND, chartSliderTheme, chartTooltipTheme } from '@/composables/chartSurface'
import type { FermentationReading } from '@/composables/useFermentationReadings'
import { calendarDay } from '@/composables/calendarDay'
import { formatDate, formatDateTime } from '@/lib/dates'
import { isFilled } from '@/lib/numberBox'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// Devices feeding the batch
// ---------------------------------------------------------------------------

/** The parts of a device the "last reported" line reads. */
export type DeviceReportFields = Pick<
  Device,
  'last_seen_at' | 'configuration' | 'quiet_after_seconds' | 'reported_here'
> & { is_active?: boolean }

// The iSpindel reports over Wi-Fi; a Tilt is Bluetooth. Every device used to
// get the Bluetooth glyph, which was wrong for the only type that can report.
export const deviceIcon = (device: Pick<Device, 'device_type'> | null | undefined) =>
  device?.device_type === 'tilt' ? 'mdi:bluetooth' : 'mdi:wifi'

/**
 * How long we wait before calling a device late.
 *
 * The API's `quiet_after_seconds` (#563): three of the intervals the device
 * itself reports, at least 10 minutes, an hour when it has not said -- the
 * rule behind the dashboard's "device quiet" and the ntfy alert, so the three
 * never disagree. This used to read `configuration.update_interval`, which
 * nothing ever wrote, so every device was late after a fixed 45 minutes.
 */
export const DEFAULT_LATE_AFTER_S = 3600
export const lateAfterMs = (
  device: Pick<Device, 'quiet_after_seconds' | 'configuration'> | null | undefined
) => {
  const seconds = Number(device?.quiet_after_seconds)
  return (seconds > 0 ? seconds : DEFAULT_LATE_AFTER_S) * 1000
}

export const deviceIsLate = (device: DeviceReportFields, now = Date.now()) => {
  if (!device.last_seen_at || device.reported_here === false || device.is_active === false) return true
  const seen = new Date(device.last_seen_at).getTime()
  if (Number.isNaN(seen)) return true
  return now - seen > lateAfterMs(device)
}

export const deviceStatusLabel = (device: DeviceReportFields, now = Date.now()) => {
  // It is heard all the same, so "last reported" would sound fine (#362).
  if (device.is_active === false) return tx('is inactive: its readings are not stored. Activate it in Settings > External Devices.')
  if (!device.last_seen_at || device.reported_here === false) return tx('has not reported yet')
  const seen = new Date(device.last_seen_at)
  if (Number.isNaN(seen.getTime())) return tx('has not reported yet')
  const minutes = Math.round((now - seen.getTime()) / 60000)
  const when =
    minutes < 1
      ? tx('just now')
      : minutes < 60
        ? tx('{0} min ago', [minutes])
        : formatDateTime(seen)
  return deviceIsLate(device, now)
    ? tx('last reported {0} -- longer ago than expected', [when])
    : tx('last reported {0}', [when])
}

// ---------------------------------------------------------------------------
// The chart
// ---------------------------------------------------------------------------

/** The chart's colours, light and dark, as ECharts option fragments. */
export const chartTheme = (isDark: boolean) => {
  const { text, grid, line, legend, off } = chartAxisColours(isDark)
  return {
    chart: {
      // The card shows through, in both modes (#695: the dark plot was a
      // different grey from its card).
      backgroundColor: CHART_BACKGROUND,
      // The app's own font (lib/echarts.ts reads it off the chart's box).
      textStyle: { fontFamily: 'inherit' },
    },
    xAxis: {
      axisLabel: { color: text },
      nameTextStyle: { color: text },
      axisLine: { lineStyle: { color: line } },
      axisTick: { lineStyle: { color: line } },
    },
    yAxis: {
      axisLabel: { color: text },
      nameTextStyle: { color: text },
      splitLine: { lineStyle: { color: grid } },
    },
    legend: {
      textStyle: { color: legend },
      inactiveColor: off,
      pageTextStyle: { color: text },
      pageIconColor: legend,
      pageIconInactiveColor: line,
    },
    tooltip: chartTooltipTheme(isDark),
    slider: chartSliderTheme(isDark),
  }
}

export const METRIC_TOGGLES: { key: ChartToggleKey; label: string }[] = [
  { key: 'gravity', label: tx('Gravity') },
  { key: 'temperature', label: tx('Temperature') },
  { key: 'ph', label: 'pH' },
  { key: 'pressure', label: tx('Pressure') },
  { key: 'target', label: tx('Target') },
  // Timeline notes (0076): markers, lines and windows on the chart.
  { key: 'notes', label: tx('Notes') },
]

/**
 * The conditioning page's switches: what a keg or a bottle has. No gravity
 * and no pH (the fermentation page's), and the carbonation estimate. Bottles
 * have no pressure to read.
 */
export const conditioningMetricToggles = (
  pressure: boolean
): { key: ChartToggleKey; label: string }[] => [
  { key: 'temperature', label: tx('Temperature') },
  ...(pressure ? [{ key: 'pressure' as const, label: tx('Pressure') }] : []),
  { key: 'carbonation', label: tx('Carbonation') },
  { key: 'target', label: tx('Target') },
  { key: 'notes', label: tx('Notes') },
]

/** A toggle's swatch: the metric's colour with one fermenter, else neutral. */
export const swatchColor = (key: ChartToggleKey, multiSource: boolean, isDark = false) => {
  const metric = isDark ? METRIC_COLORS_DARK : METRIC_COLORS
  if (key === 'target') return (isDark ? TARGET_COLORS_DARK : TARGET_COLORS).temperature
  if (key === 'notes') return 'currentColor'
  // The estimate's own colour (`carbonationColour`).
  if (key === 'carbonation') return metric.ph
  return multiSource ? 'currentColor' : metric[key]
}

/** Dashes as on the chart: temperature short, the plan's target long. */
export const swatchDash = (key: ChartToggleKey) =>
  key === 'temperature' ? '3 2' : key === 'target' ? '6 3' : undefined

export const toggleIn = <T>(list: T[], item: T) =>
  list.includes(item) ? list.filter((x) => x !== item) : [...list, item]

// ---------------------------------------------------------------------------
// Readings
// ---------------------------------------------------------------------------

export const fixedOrDash = (value: number | null | undefined, digits: number) =>
  value == null ? '—' : value.toFixed(digits)

export const formatReadingTime = (date: string | number) => formatDateTime(date)

export interface ReadingSummaryRow {
  key: string
  name: string
  count: number
  last: string
}

/** Per fermenter: how many readings, and when the newest arrived. */
export const readingSummaryRows = (
  readings: Pick<FermentationReading, 'device_id' | 'removed_device' | 'timestamp' | 'in_future'>[],
  deviceNames: Record<string, string>
): ReadingSummaryRow[] => {
  const rows = new Map<string, ReadingSummaryRow>()
  for (const r of readings) {
    const key = sourceKeyOf(r.device_id, r.removed_device)
    const row = rows.get(key) ?? { key, name: sourceNameOf(key, deviceNames), count: 0, last: '' }
    row.count++
    // One dated in the future has not arrived yet (#313).
    if (!r.in_future && (!row.last || new Date(r.timestamp).getTime() > new Date(row.last).getTime())) row.last = r.timestamp
    rows.set(key, row)
  }
  return [...rows.values()].sort((a, b) => compareSources(a.key, b.key))
}

// ---------------------------------------------------------------------------
// The reading form
// ---------------------------------------------------------------------------

export interface ReadingForm {
  timestamp: string
  gravity: string
  temperature: string
  ph: string
  pressure_bar: string
  notes: string
  device_id: string
  excluded: boolean
}

// The time box is an `<input type="datetime-local">`: it shows and returns
// local wall-clock time. It used to be pre-filled with
// `toISOString().slice(0, 16)`, which is the UTC clock -- so in Central Europe
// "now" read an hour early (two in summer), and saving sent that wrong hour
// back as if it were local. `toLocalInput` is the same helper the note dialog
// uses.
export const emptyReadingForm = (): ReadingForm => ({
  timestamp: toLocalInput(Date.now()),
  gravity: '',
  temperature: '',
  ph: '',
  // Spunding gauge, bar (0074).
  pressure_bar: '',
  notes: '',
  // Select value; '' until a fermenter is chosen.
  device_id: '',
  // Hidden from the chart (0075); only offered when editing.
  excluded: false,
})

/** The fields of a reading the edit form is filled in from. */
export type ReadingFormSource = Pick<
  FermentationReading,
  'timestamp' | 'gravity' | 'temperature' | 'ph' | 'pressure_bar' | 'notes' | 'device_id' | 'excluded' | 'impossible'
>

/** A reading the dialog can open: the form's fields plus the id to save to. */
export type EditableReading = ReadingFormSource & Pick<FermentationReading, 'id'>

/** The form filled in from a reading, to edit it. */
export const readingFormFrom = (reading: ReadingFormSource): ReadingForm => ({
  timestamp: toLocalInput(reading.timestamp),
  gravity: reading.gravity?.toString() ?? '',
  temperature: reading.temperature?.toString() ?? '',
  ph: reading.ph?.toString() ?? '',
  pressure_bar: reading.pressure_bar != null ? String(reading.pressure_bar) : '',
  notes: reading.notes || '',
  device_id: reading.device_id != null ? String(reading.device_id) : '',
  excluded: !!reading.excluded,
})

/** What is wrong with the reading form, by its boxes; `form` is for the whole. */
export type ReadingProblems = Partial<Record<keyof ReadingForm | 'form', string>>

/** Whether the form says anything: a figure, or a note. */
const saysSomething = (form: ReadingForm) =>
  [form.gravity, form.temperature, form.ph, form.pressure_bar].some(isFilled) || !!form.notes.trim()

/**
 * What has to be put right before the reading can be saved (#252). An empty
 * reading says nothing and only makes a gap in the chart, so a new one is
 * refused. One that was saved empty before can still be opened and hidden.
 */
export const readingProblems = (
  form: ReadingForm,
  editing: ReadingFormSource | null,
  fermenterRequired: boolean
): ReadingProblems => {
  const problems: ReadingProblems = {}
  if (fermenterRequired && !form.device_id) {
    problems.device_id = tx('Choose the fermenter this reading was taken from.')
  }
  if (Number.isNaN(new Date(form.timestamp).getTime())) {
    problems.timestamp = tx('Enter the date and time.')
  }
  if (!saysSomething(form) && (!editing || saysSomething(readingFormFrom(editing)))) {
    problems.form = tx('Enter at least one figure, or a note.')
  }
  return problems
}

/** As `CLOCKS_DIFFER` on the server: a clock a little ahead is not the future. */
const CLOCKS_DIFFER_MS = 10 * 60_000

/** The first day a reading of the batch can be of: brewed, or the yeast went in. */
export const firstReadingDay = (
  brewDate: string | null | undefined,
  startedAt: string | null | undefined
): string | null =>
  [calendarDay(brewDate), startedAt ? calendarDay(new Date(startedAt)) : null]
    .filter((day): day is string => !!day)
    .sort()[0] ?? null

/**
 * What to ask about a reading's date before it is saved, or null (#313): in
 * the future, or before the brew day. A slip in the year is easy to make.
 *
 * `offered` is what the time box held when the dialog opened: "now", or the
 * reading's own time. Left alone, there is nothing to ask. Today never is
 * before the brew day either, whatever day was planned. Days are the brewer's.
 */
export const dateQuestion = (
  timestamp: string,
  offered: string,
  firstDay: string | null,
  now = Date.now()
): string | null => {
  const taken = new Date(timestamp)
  if (timestamp === offered || Number.isNaN(taken.getTime())) return null
  if (taken.getTime() > now + CLOCKS_DIFFER_MS) {
    return tx('{0} is in the future, and the reading does not count until then. Is the date right?', [formatDateTime(taken)])
  }
  const day = calendarDay(taken)!
  if (firstDay && day < firstDay && day < calendarDay(new Date(now))!) {
    return tx('{0} is before the brew day, {1}. Is the date right?', [formatDate(day), formatDate(firstDay)])
  }
  return null
}

/** A number box's figure; null for an empty box, and only for that. */
const figure = (value: string | number): number | null =>
  isFilled(value) ? parseFloat(String(value)) : null

/** The body sent to add (`editing` null) or change a reading. */
export const readingPayload = (
  form: ReadingForm,
  editing: Pick<FermentationReading, 'timestamp' | 'gravity' | 'impossible'> | null
) => {
  // An edit that leaves the time box alone keeps the reading's own instant.
  // The box only holds minutes, so re-reading it would silently drop a
  // device reading's seconds on every edit of a note or a pH.
  const timestamp =
    editing && form.timestamp === toLocalInput(editing.timestamp)
      ? new Date(editing.timestamp).toISOString()
      : new Date(form.timestamp).toISOString()
  const data: Record<string, unknown> = {
    timestamp,
    // 0 °C is a cold crash, not an empty box (#279).
    gravity: figure(form.gravity),
    temperature: figure(form.temperature),
    ph: figure(form.ph),
    pressure_bar: figure(form.pressure_bar),
    notes: form.notes || null,
  }
  if (!editing && form.device_id) {
    data.device_id = Number(form.device_id)
  }
  if (editing) data.excluded = !!form.excluded
  // A gravity the device sent and nobody touched is not typed in anew: the
  // server refuses 30.5 as such, and with it the note or "Hide" (#312).
  if (editing?.impossible?.includes('gravity') && data.gravity === editing.gravity) delete data.gravity
  return data
}
