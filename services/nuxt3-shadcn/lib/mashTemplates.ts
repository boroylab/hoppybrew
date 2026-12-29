/**
 * The Hochkurz template's rests until December 2026: no rest near 63 °C, so
 * nothing made the dry beer it promised (#308).
 */
const OLD_HOCHKURZ = '45/20 72/30 76/10'

interface Rest {
  step_temp?: number | null
  step_time?: number | null
}

/** Whether a profile's steps are that template's, unchanged. */
export const isOldHochkurz = (steps: readonly Rest[]): boolean =>
  steps.map((step) => `${Number(step.step_temp)}/${Number(step.step_time)}`).join(' ') === OLD_HOCHKURZ
