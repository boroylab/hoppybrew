/**
 * The Mashing card's pure parts (#66): the mash pH readout and the
 * water-chemistry request, the mash steps as chart curves, the learned heat
 * profile and the sparge-water lead time.
 *
 * Extracted from components/batch/BrewDayWorkflow.vue, next to brewDay.ts.
 */
import {
  MASH_PH_MAX,
  MASH_PH_MIN,
  MASH_PH_POSSIBLE,
  MASH_PH_TARGET,
  RAMP_TO_BOIL_TEMP,
  type BrewDayState,
} from '@/composables/brewDay'
import { tx } from '@/lib/translate'

export interface MashPhReadout {
  measured: number
  inRange: boolean
  offset: number | null
  /** `check`: no mash has this pH, so there is no advice to give on it. */
  tone: 'ok' | 'high' | 'low' | 'check'
  dose: string | null
}

/** The measured mash pH against the target window, with a dose to correct it. */
export function mashPhReadout(measured: number | null, predicted: number | null): MashPhReadout | null {
  if (measured == null || !Number.isFinite(Number(measured))) return null
  if (measured < MASH_PH_POSSIBLE.min || measured > MASH_PH_POSSIBLE.max) {
    return { measured, inRange: false, offset: null, tone: 'check', dose: null }
  }
  const inRange = measured >= MASH_PH_MIN && measured <= MASH_PH_MAX
  const offset = predicted != null ? Math.round((measured - predicted) * 100) / 100 : null
  let tone: 'ok' | 'high' | 'low' = 'ok'
  let dose: string | null = null
  if (measured > MASH_PH_MAX) {
    tone = 'high'
    const mlPer10L = Math.max(0.1, Math.round(((measured - MASH_PH_TARGET) / 0.1) * 10) / 10)
    dose = tx('Add acid to lower it: roughly {0} mL of 88% lactic acid per 10 L of mash. Add half of it, stir and measure again.', [mlPer10L])
  } else if (measured < MASH_PH_MIN) {
    tone = 'low'
    const gPer10L = Math.max(0.5, Math.round(((MASH_PH_TARGET - measured) / 0.1) * 10) / 10)
    dose = tx('Raise it: roughly {0} g of baking soda per 10 L of mash. Add half of it, stir and measure again.', [gPer10L])
  }
  return { measured, inRange, offset, tone, dose }
}

/** An ion of a water profile, in ppm; older rows may carry it as text. */
type IonValue = number | string | null

/** The ions of the target water profile the mash pH estimate reads. */
export interface MashPhWater {
  calcium?: IonValue
  magnesium?: IonValue
  sodium?: IonValue
  chloride?: IonValue
  sulfate?: IonValue
  bicarbonate?: IonValue
}

/**
 * The fields of a batch fermentable line (`batch.inventory_fermentables`) the
 * mash pH estimate reads. `color` is in the stored malt colour unit, which the
 * caller passes on as `colourUnit`.
 */
export interface MashPhFermentable {
  name?: string | null
  amount?: number | string | null
  color?: number | string | null
  type?: string | null
  /** False for what goes in after the mash; the server says. */
  mashed?: boolean | null
}

/**
 * The water-chemistry calculator's body for this water and this batch's own
 * grain bill (#429); null without a target water profile or without grain.
 */
export function mashPhRequestBody(
  water: MashPhWater | null,
  fermentables: MashPhFermentable[],
  colourUnit: string,
  /** The planned mash water, litres (#265); without it the server assumes 3 L/kg. */
  mashWaterL?: number | null
) {
  const grist = fermentables
    .filter((f) => f.mashed !== false)
    .map((f) => ({
      ...(f.name ? { name: String(f.name).slice(0, 200) } : {}),
      weight_kg: Number(f.amount) || 0,
      color: Math.max(0, Number(f.color) || 0),
      ...(f.type ? { type: String(f.type).slice(0, 100) } : {}),
    }))
    .filter((f) => f.weight_kg > 0)
  if (!water || grist.length === 0) return null
  const ion = (value: unknown) => Math.max(0, Number(value) || 0)
  return {
    water_profile: {
      calcium: ion(water.calcium),
      magnesium: ion(water.magnesium),
      sodium: ion(water.sodium),
      chloride: ion(water.chloride),
      sulfate: ion(water.sulfate),
      bicarbonate: ion(water.bicarbonate),
    },
    grist: grist.slice(0, 50),
    color_unit: colourUnit,
    ...(mashWaterL ? { mash_water_l: mashWaterL } : {}),
    target_ph: MASH_PH_TARGET,
  }
}

/**
 * The fields of a mash step (`GET /mash/{id}/steps`) the brew day reads.
 * Numbers may arrive as strings from older rows, hence `Number()` below.
 */
export interface BrewDayMashStep {
  id?: number | string | null
  name?: string | null
  step_temp?: number | string | null
  step_time?: number | string | null
  ramp_time?: number | string | null
}

/** Whether nobody said how long this step takes; 0 is an answer, and the ramp to the boil has no rest. */
export const mashStepUntimed = (s: BrewDayMashStep) =>
  (s.step_time === null || s.step_time === undefined || s.step_time === '') && !(Number(s.step_temp) >= RAMP_TO_BOIL_TEMP)

/** A mash step's key in `mashActuals`. */
export const mashStepKey = (s: Pick<BrewDayMashStep, 'id'> | null | undefined, i: number) =>
  String(s?.id ?? `idx-${i}`)

/**
 * What brews taught an equipment, by the temperature reached: the mean of `n`
 * brews. `brews` has the minutes by batch id; an average from before #355 has none.
 */
export type LearnedRamps = Record<string, { avgMin: number; n: number; brews?: Record<string, number> }>
export type MashActuals = BrewDayState['mashActuals']

/** The step the kettle heats from before step `i`; none before the first, where the mash starts. */
const stepBefore = (steps: BrewDayMashStep[], i: number) => steps.slice(0, i).reverse().find((s) => Number(s.step_temp))

/**
 * Learned ramp (minutes) the gear typically takes to reach step `i`. Never for
 * the first one: the mash starts there, whatever it once took to heat up to
 * that temperature from another rest (#333).
 */
export function learnedRampFor(learned: LearnedRamps, steps: BrewDayMashStep[], i: number): number | null {
  if (!stepBefore(steps, i)) return null
  const r = learned[String(Number(steps[i].step_temp))]
  return r && Number.isFinite(r.avgMin) ? r.avgMin : null
}

/** Degrees a minute a kettle is taken to heat a mash, for a step that has no ramp time. */
export const MASH_RAMP_C_PER_MIN = 1

/**
 * How long the kettle heats before step `i`: the time typed for it (0 is one),
 * else the climb from the step before. The mash starts at its first step.
 */
export function plannedRamp(steps: BrewDayMashStep[], i: number): number {
  const typed = steps[i].ramp_time
  if (typed !== null && typed !== undefined && typed !== '') return Number(typed) || 0
  const before = stepBefore(steps, i)
  const to = Number(steps[i].step_temp)
  return before && to ? Math.abs(to - Number(before.step_temp)) / MASH_RAMP_C_PER_MIN : 0
}

/** The ramps recorded in this batch that teach its gear something, by the temperature reached. */
export function rampsToLearn(steps: BrewDayMashStep[], actuals: MashActuals): Record<string, number> {
  const recorded: Record<string, number[]> = {}
  steps.forEach((s, i) => {
    const actual = actuals[mashStepKey(s, i)]?.ramp
    const temp = Number(s.step_temp)
    if (actual == null || !Number.isFinite(temp) || !stepBefore(steps, i)) return
    ;(recorded[String(temp)] ??= []).push(actual)
  })
  return Object.fromEntries(
    Object.entries(recorded).map(([temp, minutes]) => [temp, minutes.reduce((sum, m) => sum + m, 0) / minutes.length])
  )
}

/**
 * Put this batch's ramps into the gear's average. A batch counts once: what it
 * gave when it was saved before is taken out first (#355).
 */
export function foldLearnedRamps(learned: LearnedRamps, recorded: Record<string, number>, batchId: number | string): LearnedRamps {
  const ramps: LearnedRamps = {}
  for (const temp of new Set([...Object.keys(learned), ...Object.keys(recorded)])) {
    const { avgMin = 0, n: counted = 0, brews: { [batchId]: before, ...brews } = {} } = learned[temp] ?? {}
    const now = recorded[temp]
    if (before === undefined && now === undefined) {
      ramps[temp] = learned[temp]
      continue
    }
    const n = counted - (before === undefined ? 0 : 1) + (now === undefined ? 0 : 1)
    if (n <= 0) continue
    ramps[temp] = {
      avgMin: Math.round(((avgMin * counted - (before ?? 0) + (now ?? 0)) / n) * 10) / 10,
      n,
      brews: now === undefined ? brews : { ...brews, [batchId]: now },
    }
  }
  return ramps
}

export interface MashChartStep {
  name: string
  temperature: number
  hold: number
  ramp: number
}

/** Mash steps → the temperature-profile chart, preferring the gear's learned ramps. */
export function toMashChartSteps(steps: BrewDayMashStep[], learned: LearnedRamps): MashChartStep[] {
  return steps.map((s, i) => ({
    name: s.name || 'Step',
    temperature: Number(s.step_temp) || 0,
    hold: Number(s.step_time) || 0,
    ramp: learnedRampFor(learned, steps, i) ?? plannedRamp(steps, i),
  }))
}

/** Whether at least one actual ramp or temp has been recorded. */
export function hasAnyMashActual(steps: BrewDayMashStep[], actuals: MashActuals): boolean {
  return steps.some((s, i) => {
    const a = actuals[mashStepKey(s, i)]
    return Boolean(a && (a.ramp != null || a.temp != null))
  })
}

/**
 * The "as-brewed" overlay: each step uses the actual ramp/temp recorded,
 * falling back to the planned value; null until one actual exists.
 */
export function toMashActualChartSteps(steps: BrewDayMashStep[], actuals: MashActuals): MashChartStep[] | null {
  if (!hasAnyMashActual(steps, actuals)) return null
  return steps.map((s, i) => {
    const a = actuals[mashStepKey(s, i)] || { ramp: null, temp: null }
    return {
      name: s.name || 'Step',
      temperature: a.temp != null ? a.temp : Number(s.step_temp) || 0,
      hold: Number(s.step_time) || 0,
      ramp: a.ramp != null ? a.ramp : plannedRamp(steps, i),
    }
  })
}

/**
 * Minutes from the start of the mash timer to the end of the last rest. The
 * timer runs on while the kettle heats, so the ramps count; the ramp to the
 * boil is not mash. Null without steps, or when one has no time.
 */
export function plannedMashEndMinutes(steps: BrewDayMashStep[], learned: LearnedRamps): number | null {
  if (!steps.length || steps.some(mashStepUntimed)) return null
  return toMashChartSteps(steps, learned)
    .filter((s) => s.temperature < RAMP_TO_BOIL_TEMP)
    .reduce((sum, s) => sum + s.hold + s.ramp, 0)
}

/** Minutes into the mash at which to start heating the sparge water. */
export function spargeHeatAtMinutes(leadMinutes: unknown, plannedEnd: number | null): number | null {
  const lead = Number(leadMinutes)
  if (!Number.isFinite(lead) || lead <= 0 || !plannedEnd) return null
  return Math.max(0, plannedEnd - lead)
}
