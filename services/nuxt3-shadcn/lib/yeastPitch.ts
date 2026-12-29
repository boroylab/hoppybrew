/**
 * What the pages with a yeast calculator share (#261): the kind of yeast a
 * recipe has, the rate it is pitched at, and how it is sold. How much is needed
 * is worked out by the server (`calculate_yeast_starter`), asked through
 * `useYeastPitch`.
 */
import { tx } from '@/lib/translate'

/**
 * Million cells per mL per degree Plato: 0.75 for ales and 1.5 for lagers are
 * the rates in White and Zainasheff, "Yeast" (Brewers Publications, 2010).
 */
export const PITCH_RATES = { ale: 0.75, lager: 1.5 } as const

/** The rates to choose from, each with what it is for. */
export const PITCH_RATE_CHOICES = [
  { value: 0.35, label: tx('0.35 - Low (Saisons, some Belgian styles)') },
  { value: 0.5, label: tx('0.5 - Less than usual for an ale') },
  { value: PITCH_RATES.ale, label: tx('0.75 - Ales') },
  { value: 1, label: tx('1.0 - Between ale and lager (Kölsch, Altbier)') },
  { value: PITCH_RATES.lager, label: tx('1.5 - Lagers and very strong ales') },
  { value: 2, label: tx('2.0 - Strong lagers') },
] as const

/** How yeast is sold, as the server takes it. */
export const YEAST_PACKS = {
  dry: { yeast_form: 'dry' },
  liquid: { yeast_form: 'liquid', cells_per_package_billions: 100 },
  liquid_xl: { yeast_form: 'liquid', cells_per_package_billions: 200 },
} as const
export type YeastPack = keyof typeof YEAST_PACKS
export const YEAST_PACK_CHOICES: { value: YeastPack; label: string }[] = [
  { value: 'dry', label: tx('Dry yeast') },
  { value: 'liquid', label: tx('Liquid yeast, 100 billion cells a pack') },
  { value: 'liquid_xl', label: tx('Liquid yeast, 200 billion cells a pack') },
]

/** Grams in a sachet of dry yeast that does not say (the server's `DRY_SACHET_G`). */
export const DRY_SACHET_G = 11.5

/** The fields of a recipe's or a batch's yeast that are read here. */
export interface PitchedYeast {
  name?: string | null
  type?: string | null
  form?: string | null
  amount_is_weight?: boolean | null
  max_temperature?: number | string | null
  add_to_secondary?: boolean | null
}

/**
 * A yeast that stops at 18 °C is a lager: every lager in the table of equivalents
 * that is brewed cold ends there or below, and no ale does.
 */
const LAGER_UP_TO_C = 18

/**
 * By any of its type, its name and its temperatures: a new yeast is an "Ale"
 * until somebody changes it, and half the yeast is worse than too much.
 */
export function isLagerYeast(yeast: PitchedYeast | null | undefined): boolean {
  if (/lager/i.test(`${yeast?.type ?? ''} ${yeast?.name ?? ''}`)) return true
  const highest = Number(yeast?.max_temperature)
  return highest > 0 && highest <= LAGER_UP_TO_C
}

/** Dry by its form; without one, dry when the recipe weighs it. */
export function isDryYeast(yeast: PitchedYeast | null | undefined): boolean {
  const form = yeast?.form?.trim()
  return form ? /dry/i.test(form) : Boolean(yeast?.amount_is_weight)
}

export const pitchRateOf = (yeast: PitchedYeast | null | undefined): number =>
  isLagerYeast(yeast) ? PITCH_RATES.lager : PITCH_RATES.ale

/** The yeast that ferments the beer: the first that is not for the secondary. */
export const mainYeast = <T extends PitchedYeast>(yeasts: readonly T[] | null | undefined): T | null =>
  yeasts?.find((yeast) => !yeast.add_to_secondary) ?? yeasts?.[0] ?? null
