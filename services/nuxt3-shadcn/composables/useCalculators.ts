/**
 * What the calculator panels share in the browser: reading the boxes and
 * printing the answer. No brewing formula lives here (#428).
 *
 * Until #428 this file was "all brewing formulas, centralised": ABV, Tinseth,
 * Morey, strike water, dilution, pitch rate, efficiency, attenuation and two
 * Plato conversions, every one of them a second copy of a function in
 * `services/backend/modules/brewing_calculations.py` (and the pitch rate a
 * third: `components/recipe/YeastPitchCalculator.vue` had its own). The copies
 * agreed only where somebody had compared them by hand. They are gone; a panel
 * that needs a number asks `POST /api/calculators/...` through
 * `useCalculatorRequest`, and `tests/fixtures/calculator_contract.json` in the
 * backend holds both sides to the same requests and the same answers.
 *
 * `services/backend/tests/test_endpoints/test_calculator_contract.py` fails if
 * a formula constant reappears in the frontend.
 */

/** What a figure can possibly be: outside it, a slip was typed (#259). */
export interface PossibleRange {
  min: number
  max: number
}

/**
 * Wide on purpose: a figure is only called impossible when no brewer has it.
 * 12.5 as a gravity is degrees Plato, 58 as a pH is 5.8, and 24 volumes of
 * CO2 are 2.4. Gravity and CO2 are the bounds the packaging record has too.
 */
export const POSSIBLE = {
  gravity: { min: 0.98, max: 1.25 },
  wortGravity: { min: 1.001, max: 1.25 },
  co2Volumes: { min: 0.1, max: 6 },
  beerTemperature: { min: 0, max: 50 },
  fermenterPsi: { min: 0, max: 60 },
  // A hop extract has up to about 60 % alpha acid.
  alphaAcid: { min: 0, max: 70 },
  boilMinutes: { min: 0, max: 600 },
  volume: { min: 0.1, max: 100000 },
  grainTemperature: { min: -10, max: 45 },
  mashTemperature: { min: 20, max: 90 },
  mashThickness: { min: 1, max: 20 },
  percent: { min: 0, max: 100 },
  // What the yeast calculator's endpoint takes.
  pitchRate: { min: 0.05, max: 5 },
  cellsPerPack: { min: 10, max: 500 },
  viability: { min: 1, max: 100 },
  storageTemperature: { min: -30, max: 60 },
  hopGrams: { min: 0, max: 1000000 },
  maltKilograms: { min: 0, max: 10000 },
  maltColour: { min: 0, max: 5000 },
  // What the mash pH endpoint takes.
  ionPpm: { min: 0, max: 2000 },
} as const satisfies Record<string, PossibleRange>

/** A box whose number cannot be right, and what it could be. */
export interface ImpossibleInput extends PossibleRange {
  label: string
}

/** Why there is no question to ask: a box is empty (its label) or impossible. */
export type InputGap = string | ImpossibleInput

/**
 * The first box that stands in the way of an answer, or null when every one
 * holds a number that can be right (#431, #259). An empty box is its label; a
 * number outside its range in `possible` comes with that range.
 *
 * A number box bound with `v-model.number` does not hand back 0 when it is
 * emptied: it hands back `''` (or `NaN`, depending on the browser and on how
 * the box got empty). Neither is a number, and neither is worth sending to the
 * server, which would only answer 422 at someone who is mid-edit. Asking first
 * lets a calculator show a dash and name the box that is waiting.
 *
 * `fields` maps the label the brewer reads to the value in the box, in the
 * order the boxes appear, so the first gap on screen is the one that is named.
 */
export function missingInput(fields: Record<string, unknown>): string | null
export function missingInput(
  fields: Record<string, unknown>,
  possible: Record<string, PossibleRange>
): InputGap | null
export function missingInput(
  fields: Record<string, unknown>,
  possible: Record<string, PossibleRange> = {}
): InputGap | null {
  for (const [label, value] of Object.entries(fields)) {
    if (typeof value !== 'number' || !Number.isFinite(value)) return label
    const range = possible[label]
    if (range && (value < range.min || value > range.max)) {
      return { label, min: range.min, max: range.max }
    }
  }
  return null
}

/**
 * A result for the page: fixed decimals, or a dash when there is no number to
 * show (an input is missing, or no answer has arrived yet).
 */
export function formatResult(
  value: number | null | undefined,
  decimals: number
): string {
  return typeof value === 'number' && Number.isFinite(value)
    ? value.toFixed(decimals)
    : '-'
}
