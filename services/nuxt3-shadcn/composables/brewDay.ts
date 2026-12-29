/**
 * The guided brew day's pure parts (#66): its saved state, the constants and
 * checklists, and the arithmetic behind the timers, the boil timeline, the
 * mash pH readout and the learned heat profile.
 *
 * Extracted from components/batch/BrewDayWorkflow.vue. Nothing here touches
 * Vue or the network, so every rule can be tested on its own.
 */
import type { MashPhFermentable } from '@/composables/brewDayMash'
import type { BatchVolumes } from '@/composables/brewVolumes'
import { amountText, weighedText } from '@/lib/amountText'
import { tx } from '@/lib/translate'

/**
 * The fields of the batch the brew-day composables read (#239). The workflow
 * hands them the whole batch; ids may be numbers or numeric strings.
 */
export interface BrewDayBatch {
  id?: number | string | null
  updated_at?: string | null
  batch_size?: number | string | null
  /** What was typed on the planning page's Water card. */
  water_plan?: unknown
  /** The saved screen state; `restoreBrewDayState` accepts any shape. */
  brew_day_state?: unknown
  mash_profile_id?: number | string | null
  equipment_id?: number | string | null
  target_water_profile_id?: number | string | null
  fermentation_profile_id?: number | string | null
  fermentation_plan?: { id: number } | null
  recipe?: { boil_time?: number | string | null } | null
}

/** What a recipe that says nothing about the boil is counted with, minutes. */
const BOIL_DEFAULT_MIN = 60

/** The recipe's boil, minutes. 0 is an answer; a missing one is `assumed`, and the page says so. */
export function boilLength(boilTime: number | string | null | undefined): { minutes: number; assumed: boolean } {
  const minutes = boilTime === '' ? NaN : Number(boilTime ?? NaN)
  return minutes >= 0 ? { minutes, assumed: false } : { minutes: BOIL_DEFAULT_MIN, assumed: true }
}

/** How the brew-day composables read the current batch. */
export type BrewDayBatchSource = () => BrewDayBatch | null | undefined

export interface BrewDayState {
  init: Record<string, boolean>
  brewStartedAt: string | null
  mashStartedAt: string | null
  mashPh: number | null
  mashCorrections: string
  // Per-step actuals recorded live, keyed by mash step id. `ramp` = actual minutes
  // taken to climb to this step, `temp` = actual °C reached. The planned profile only
  // guesses the ramps; these are the real heat behaviour of the brew gear.
  mashActuals: Record<string, { ramp: number | null; temp: number | null }>
  boilStartedAt: string | null
  boilAdditionsDone: Record<string, boolean>
  // Which alarms have sounded on some device (#324). Each device rings once by
  // itself, whatever this says (`lib/rungAlarms.ts`, #425); one opened long
  // after an alarm that another device rang stays silent about it. Keyed by
  // event, so resetting one timer clears only its own.
  alarmsFired: Record<string, boolean>
  // The language of the page a timer was started on: the server sends the same
  // alarms to the phone, in these words (modules/brew_day_alarms.py).
  alarmLanguage: string | null
  // Minutes the separate sparge kettle needs to reach sparge temperature; the
  // "start heating" alarm goes off this long before the mash is planned to end.
  // 'off' when the box was emptied: nothing saved at all means the usual 45.
  spargeHeatMinutes: number | typeof SPARGE_HEAT_OFF | null
  // Whirlpool / hopstand after the boil: drop to ~80°C, add aroma hops, recirculate.
  whirlpoolStartedAt: string | null
  whirlpoolTargetTemp: number | null
  whirlpoolActualTemp: number | null
  whirlpoolMinutes: number | null
  whirlpoolHopsDone: Record<string, boolean>
  chillTemp: number | null
  chillTransferred: boolean
  chillPitched: boolean
  cleaning: Record<string, boolean>
  // When each brew-day measurement was saved from its prompt (#457), keyed by
  // the batch column (`pre_boil_volume_l`, `measured_og`, ...), as an ISO
  // time. The values themselves are batch columns; only the time of day is
  // brew-day state, so the batch page can say "pre-boil 29.5 L at 11:05".
  volumesRecordedAt: Record<string, string>
}

// A separate sparge kettle (e.g. a 40 L electric kettle heating ~25 L from cold) takes
// roughly this long to reach 76-78 °C. Editable per brew on the Mashing card.
export const SPARGE_HEAT_DEFAULT_MIN = 45
export const SPARGE_HEAT_OFF = 'off'

// Typical mash pH window (room-temp measurement).
export const MASH_PH_MIN = 5.2
export const MASH_PH_MAX = 5.6
export const MASH_PH_TARGET = 5.4
// No mash is outside this, even with much dark malt or alkaline water: a
// reading that is was typed wrong (58 for 5.8) or the meter is off.
export const MASH_PH_POSSIBLE = { min: 4.5, max: 6.5 }
// Whirlpool/hopstand defaults: drop to ~80°C, recirculate ~20 min.
export const WHIRLPOOL_DEFAULT_TEMP = 80
export const WHIRLPOOL_DEFAULT_MIN = 20
// The mash profile only takes you to mash-out; a 100 °C "ramp to boil" step
// makes the heat curve continuous through to the boil.
export const RAMP_TO_BOIL_TEMP = 100

/**
 * How late an alarm may be and still ring (#426).
 *
 * The timers are saved with the batch, and "came due while the tab was
 * closed" is a case the alarm is meant to cover: a brewer who reloads during
 * the mash should still hear that it finished. But the same rule rang "Mash
 * complete -- time to mash out" on every fresh visit to a batch whose mash
 * timer had been started in June and never stopped, 137 days late, and with
 * ntfy set up it would have gone to the phone as well.
 *
 * Three hours is longer than any step of a brew day and shorter than the gap
 * to the next one: inside it the alarm is late but still about the brew in
 * front of the brewer, past it the timer is one somebody forgot.
 */
export const ALARM_STALE_AFTER_MIN = 180

// Light end-of-day cleaning checklist ("clean the worst, finish tomorrow").
export const BREW_DAY_CLEANING_TASKS = [
  { key: 'kettle', label: tx('Rinse the kettle / mash tun while still warm') },
  { key: 'chiller', label: tx('Rinse & store the chiller') },
  { key: 'grain', label: tx('Empty out the spent grain & rinse') },
  { key: 'tomorrow', label: tx('Leave the deep clean for tomorrow') },
]

export const BREW_DAY_PHASES = [
  { key: 'init', label: tx('Initialization'), icon: 'mdi:clipboard-check-outline' },
  { key: 'mashing', label: tx('Mashing'), icon: 'mdi:pot-steam-outline' },
  { key: 'boil', label: tx('Boil'), icon: 'mdi:fire' },
  { key: 'chilling', label: tx('Chilling'), icon: 'mdi:snowflake' },
  { key: 'cleaning', label: tx('Cleaning'), icon: 'mdi:broom' },
]

// Prep checklist for the Initialization phase (for any brewery: it names no gear and no water).
export const BREW_DAY_INIT_TASKS = [
  {
    key: 'heatWater',
    label: tx('Heat water to strike temperature'),
    hint: tx('Measure the water, add the salts if you use any, then start heating.'),
  },
  {
    key: 'grindGrains',
    label: tx('Grind / mill the grains'),
    hint: tx('Have the milled grain ready to add to the mash.'),
  },
  {
    key: 'layoutIngredients',
    label: tx('Lay out the hops, the yeast and the rest'),
    hint: tx('Everything labelled on the table with its step and timing.'),
  },
  {
    key: 'programMash',
    label: tx('Have the mash steps ready'),
    hint: tx('The steps are on the Mashing card. If your kettle has a controller, enter them there.'),
  },
]

export function defaultBrewDayState(): BrewDayState {
  return {
    init: Object.fromEntries(BREW_DAY_INIT_TASKS.map((t) => [t.key, false])),
    brewStartedAt: null,
    mashStartedAt: null,
    mashPh: null,
    mashCorrections: '',
    mashActuals: {},
    boilStartedAt: null,
    boilAdditionsDone: {},
    alarmsFired: {},
    alarmLanguage: null,
    spargeHeatMinutes: SPARGE_HEAT_DEFAULT_MIN,
    whirlpoolStartedAt: null,
    whirlpoolTargetTemp: WHIRLPOOL_DEFAULT_TEMP,
    whirlpoolActualTemp: null,
    whirlpoolMinutes: WHIRLPOOL_DEFAULT_MIN,
    whirlpoolHopsDone: {},
    chillTemp: null,
    chillTransferred: false,
    chillPitched: false,
    cleaning: Object.fromEntries(BREW_DAY_CLEANING_TASKS.map((t) => [t.key, false])),
    volumesRecordedAt: {},
  }
}

/** The saved `brew_day_state` laid over the defaults, key by key. */
export function restoreBrewDayState(savedState: unknown): BrewDayState {
  const saved = (savedState || {}) as Partial<BrewDayState>
  const base = defaultBrewDayState()
  return {
    init: { ...base.init, ...(saved.init || {}) },
    brewStartedAt: saved.brewStartedAt ?? base.brewStartedAt,
    mashStartedAt: saved.mashStartedAt ?? base.mashStartedAt,
    mashPh: saved.mashPh ?? base.mashPh,
    mashCorrections: saved.mashCorrections ?? base.mashCorrections,
    mashActuals: { ...base.mashActuals, ...(saved.mashActuals || {}) },
    boilStartedAt: saved.boilStartedAt ?? base.boilStartedAt,
    boilAdditionsDone: { ...base.boilAdditionsDone, ...(saved.boilAdditionsDone || {}) },
    alarmsFired: { ...base.alarmsFired, ...(saved.alarmsFired || {}) },
    alarmLanguage: saved.alarmLanguage ?? base.alarmLanguage,
    spargeHeatMinutes: saved.spargeHeatMinutes ?? base.spargeHeatMinutes,
    whirlpoolStartedAt: saved.whirlpoolStartedAt ?? base.whirlpoolStartedAt,
    whirlpoolTargetTemp: saved.whirlpoolTargetTemp ?? base.whirlpoolTargetTemp,
    whirlpoolActualTemp: saved.whirlpoolActualTemp ?? base.whirlpoolActualTemp,
    whirlpoolMinutes: saved.whirlpoolMinutes ?? base.whirlpoolMinutes,
    whirlpoolHopsDone: { ...base.whirlpoolHopsDone, ...(saved.whirlpoolHopsDone || {}) },
    chillTemp: saved.chillTemp ?? base.chillTemp,
    chillTransferred: saved.chillTransferred ?? base.chillTransferred,
    chillPitched: saved.chillPitched ?? base.chillPitched,
    cleaning: { ...base.cleaning, ...(saved.cleaning || {}) },
    volumesRecordedAt: { ...(saved.volumesRecordedAt || {}) },
  }
}

/**
 * The phase the brew is actually in, so a reload mid-mash lands on Mashing
 * rather than on the finished prep checklist.
 */
export function brewDayCurrentPhase(state: BrewDayState): string {
  if (state.chillTransferred || state.chillPitched) return 'cleaning'
  if (state.whirlpoolStartedAt || state.chillTemp != null) return 'chilling'
  if (state.boilStartedAt) return 'boil'
  if (state.mashStartedAt) return 'mashing'
  if (BREW_DAY_INIT_TASKS.every((t) => state.init[t.key])) return 'mashing'
  return 'init'
}

/** Whole seconds since `startIso`, never negative; null when not started. */
export function brewDayElapsedSeconds(startIso: string | null, nowMs: number): number | null {
  if (!startIso) return null
  return Math.max(0, Math.floor((nowMs - new Date(startIso).getTime()) / 1000))
}

/** Minutes since `startIso` to one decimal (not clamped); null when not started. */
export function brewDayElapsedMinutes(startIso: string | null, nowMs: number): number | null {
  return startIso
    ? Math.round(((nowMs - new Date(startIso).getTime()) / 60000) * 10) / 10
    : null
}

/** "hh:mm:ss" since `startIso`; null when not started. */
export function formatBrewDayElapsed(startIso: string | null, nowMs: number): string | null {
  const s = brewDayElapsedSeconds(startIso, nowMs)
  if (s == null) return null
  const hh = String(Math.floor(s / 3600)).padStart(2, '0')
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0')
  const ss = String(s % 60).padStart(2, '0')
  return `${hh}:${mm}:${ss}`
}

/** A typed box's number: empty or unparsable is "not set" (null), never 0. */
export function parseBrewDayNumber(v: string): number | null {
  const n = parseFloat(v)
  return v.trim() === '' || !Number.isFinite(n) ? null : n
}

/** The fields of a batch hop line (`batch.inventory_hops`) the boil reads. */
export interface BrewDayHopLine {
  id?: number | string
  name?: string
  amount?: number | string | null
  use?: string | null
  /** Minutes before flame-out, days for a dry hop; a boil hop without one is listed as having none. */
  time?: number | string | null
  display_time?: string | null
}

/** The fields of a batch misc line (`batch.inventory_miscs`) the boil reads. */
export interface BrewDayMiscLine {
  id?: number | string
  name?: string
  amount?: number | string | null
  unit?: string | null
  display_amount?: string | null
  use?: string | null
  time?: number | string | null
}

/** A batch fermentable line (`batch.inventory_fermentables`): the brew bill and the mash pH read it. */
export interface BrewDayFermentableLine extends MashPhFermentable {
  id?: number | string
  /** The recipe says it goes in after the boil. */
  add_after_boil?: boolean | null
}

/** The fields of a batch yeast line (`batch.inventory_yeasts`) the brew bill and the chilling read. */
export interface BrewDayYeastLine {
  id?: number | string
  name?: string
  form?: string | null
  type?: string | null
  /** What it works at, in °C. */
  min_temperature?: number | string | null
  max_temperature?: number | string | null
}

/**
 * The batch as the brew-day workflow and its phase cards read it: the
 * brew-day fields, the recorded volumes (the volume prompts) and the
 * ingredient lines (the brew bill, the boil and the mash pH).
 */
export type BrewDayWorkflowBatch = BrewDayBatch &
  BatchVolumes & {
    inventory_fermentables?: BrewDayFermentableLine[] | null
    inventory_hops?: BrewDayHopLine[] | null
    inventory_miscs?: BrewDayMiscLine[] | null
    inventory_yeasts?: BrewDayYeastLine[] | null
  }

/** A hop destined for the whirlpool/hopstand rather than the boil. */
export const isWhirlpoolHop = (use: unknown) => {
  return /whirlpool|aroma|hop ?stand|flame/i.test(String(use || ''))
}

export interface BoilAddition {
  key: string
  name: string
  amount: string
  /** Minutes of boil left; null for what has a moment below, and for one nobody gave a time. */
  time: number | null
  /** It goes in before the boil, with the first wort. */
  firstWort?: true
  /** Sugar or extract: a recipe has no time for it (#403). */
  sugar?: true
  /** The recipe says after the boil. */
  afterBoil?: true
}

const isForMash = (use: unknown) => /mash/i.test(String(use || ''))
const isFirstWortHop = (use: unknown) => /first ?wort|fwh/i.test(String(use || ''))

/** Minutes of boil left, or null when the line has no time that can be one. */
function boilMinutesOf(line: BrewDayHopLine | BrewDayMiscLine): number | null {
  if (line.time == null || line.time === '') return null
  const minutes = Number(line.time)
  return Number.isFinite(minutes) && minutes >= 0 ? minutes : null
}

/**
 * What goes in for the boil, in the order it is needed: what has no time yet
 * first, so nobody finds it afterwards (#246), then the first wort hops, then
 * sugar and extract, which are not mashed (#403), then by time (60 → 0).
 * Mash, whirlpool and dry hops have their own place (#233).
 */
export function brewDayBoilAdditions(
  hops: BrewDayHopLine[],
  miscs: BrewDayMiscLine[],
  fermentables: BrewDayFermentableLine[] = []
): BoilAddition[] {
  const items: BoilAddition[] = []
  for (const h of hops) {
    const use = String(h.use || '').toLowerCase()
    if (use.includes('dry') || isWhirlpoolHop(use) || isForMash(use)) continue
    const hop = { key: `hop-${h.id}`, name: h.name, amount: weighedText('hops', h.amount) || tx('no amount') } as BoilAddition
    if (isFirstWortHop(use)) {
      items.push({ ...hop, time: null, firstWort: true })
      continue
    }
    const time = boilMinutesOf(h)
    // Only a boil hop is missing a time: one for the fermenter needs none.
    if (time !== null || !use || use.includes('boil')) items.push({ ...hop, time })
  }
  for (const m of miscs) {
    if (String(m.use || '').toLowerCase() !== 'boil') continue
    items.push({ key: `misc-${m.id}`, name: m.name, amount: amountText(m.amount, m.unit) || tx('no amount'), time: boilMinutesOf(m) } as BoilAddition)
  }
  for (const f of fermentables) {
    if (f.mashed !== false) continue
    items.push({
      key: `fermentable-${f.id}`,
      name: f.name ?? '',
      amount: weighedText('fermentables', f.amount) || tx('no amount'),
      time: null,
      ...(f.add_after_boil ? { afterBoil: true } : { sugar: true }),
    })
  }
  const place = (a: BoilAddition) => {
    if (a.afterBoil) return -1
    if (a.firstWort) return Number.MAX_VALUE
    return a.sugar ? Number.MAX_SAFE_INTEGER : a.time ?? Infinity
  }
  return items.sort((a, b) => (place(a) === place(b) ? 0 : place(b) - place(a)))
}

/** What goes into the mash beside the malt: hops, and salts and acid (#403). */
export function brewDayMashAdditions(hops: BrewDayHopLine[], miscs: BrewDayMiscLine[]): BoilAddition[] {
  return [
    ...hops
      .filter((h) => isForMash(h.use))
      .map((h) => ({ key: `hop-${h.id}`, name: h.name, amount: weighedText('hops', h.amount) || tx('no amount'), time: null }) as BoilAddition),
    ...miscs
      .filter((m) => isForMash(m.use))
      .map((m) => ({ key: `misc-${m.id}`, name: m.name, amount: amountText(m.amount, m.unit) || tx('no amount'), time: null }) as BoilAddition),
  ]
}

type Moment = Pick<BoilAddition, 'firstWort' | 'sugar' | 'afterBoil'>

/** When an addition without a time of its own goes in, as it is written. */
export function additionMoment(addition: Moment): string {
  if (addition.firstWort) return tx('before the boil')
  if (addition.sugar) return tx('usually in the boil')
  return addition.afterBoil ? tx('after the boil') : tx('no time given')
}

/** Whether somebody forgot to say when it goes in. */
export const momentMissing = ({ firstWort, sugar, afterBoil }: Moment) => !(firstWort || sugar || afterBoil)

/**
 * Additions that share the same time, so the timeline can cluster them side
 * by side instead of stacking them at the same x (where they'd hide each
 * other — e.g. a hop + a fining + a nutrient all at 10 min). One without a
 * time has no place on it.
 */
export function groupBoilAdditions(additions: BoilAddition[]) {
  const map = new Map<number, { time: number; items: BoilAddition[] }>()
  for (const a of additions) {
    if (a.time === null) continue
    const g = map.get(a.time) || { time: a.time, items: [] as BoilAddition[] }
    g.items.push(a)
    map.set(a.time, g)
  }
  return [...map.values()]
}

/** The hops whose use is Whirlpool, Aroma, Hopstand or Flameout. */
export function brewDayWhirlpoolHops(hops: BrewDayHopLine[]): BoilAddition[] {
  return hops
    .filter((h) => isWhirlpoolHop(h.use))
    .map((h) => ({ key: `whp-${h.id}`, name: h.name, amount: weighedText('hops', h.amount) || tx('no amount'), time: Number(h.time) || 0 }))
}

/** x position along the boil: an addition at "t min remaining" happens at boilTime−t. */
export function boilAdditionLeftPct(time: number, boilTime: number): number {
  if (!boilTime) return 0
  return Math.max(0, Math.min(100, ((boilTime - time) / boilTime) * 100))
}
