/**
 * Pure helpers of the Water Profiles page (pages/profiles/water.vue): the
 * row it lists, the create/edit form and how it is filled, the tab filter,
 * the style-target catalogue's shape and the Cl:SO4 wording. Extracted from
 * the page (#66).
 */
import { blankNumbersToNull } from '@/lib/blankNumbers'
import { tx } from '@/lib/translate'
import { sulfateBalance, type WaterIons } from '@/lib/waterCharacter'

export interface WaterProfileRow {
  id: number
  name: string
  profile_type: 'source' | 'target'
  calcium: number
  magnesium: number
  sodium: number
  chloride: number
  sulfate: number
  bicarbonate: number
  ph?: number
  total_alkalinity?: number
  style_category?: string
  notes?: string
  is_default: boolean
}

/** What the create/edit dialog edits and sends, in the order it is sent. */
export interface WaterProfileForm {
  name: string
  profile_type: 'source' | 'target'
  calcium: number
  magnesium: number
  sodium: number
  chloride: number
  sulfate: number
  bicarbonate: number
  // Null when not known: a profile saved without a pH opens without one,
  // rather than as 7.0 that a save would then write (#626).
  ph: number | null
  total_alkalinity?: number | null
  style_category: string
  notes: string
}

/**
 * The form's number boxes. A cleared box holds "" and is sent as null (#626);
 * the ions cannot be null, so their boxes are `required` in the dialog and a
 * blank one is the server's 422, said in the dialog.
 */
export const WATER_NUMBER_KEYS = [
  'calcium',
  'magnesium',
  'sodium',
  'chloride',
  'sulfate',
  'bicarbonate',
  'ph',
  'total_alkalinity',
] as const satisfies readonly (keyof WaterProfileForm)[]

/** What a create or an edit sends: the form, with empty number boxes null. */
export const waterProfileWriteBody = (form: WaterProfileForm) =>
  blankNumbersToNull(form, WATER_NUMBER_KEYS)

/** One style family's recommended ion ranges (#135), as the server sends it. */
export interface WaterStyleTarget {
  label: string
  description?: string
  ions?: Partial<Record<string, { min: number; max: number }>>
  so4_cl: { min: number; max: number; balance: string }
}

/** The tab filter: every profile, or only the source or target ones. */
export const filterWaterProfiles = (
  profiles: WaterProfileRow[],
  type: 'source' | 'target' | null
) => {
  if (!type) return profiles
  return profiles.filter((p) => p.profile_type === type)
}

/** The form as "New Profile" opens it. */
export const blankWaterProfileForm = (): WaterProfileForm => ({
  name: '',
  profile_type: 'source',
  calcium: 0,
  magnesium: 0,
  sodium: 0,
  chloride: 0,
  sulfate: 0,
  bicarbonate: 0,
  ph: 7.0,
  total_alkalinity: 0,
  style_category: '',
  notes: '',
})

/** The form as Edit opens it for `profile`. */
export const waterProfileFormFrom = (
  profile: WaterProfileRow
): WaterProfileForm => ({
  name: profile.name,
  profile_type: profile.profile_type,
  calcium: profile.calcium,
  magnesium: profile.magnesium,
  sodium: profile.sodium,
  chloride: profile.chloride,
  sulfate: profile.sulfate,
  bicarbonate: profile.bicarbonate,
  ph: profile.ph ?? null,
  total_alkalinity: profile.total_alkalinity ?? undefined,
  style_category: profile.style_category || '',
  notes: profile.notes || '',
})

/** 61.02 g bicarbonate for every 50.04 g of alkalinity as CaCO₃. */
const BICARBONATE_PER_CACO3 = 1.2194

/**
 * The bicarbonate an alkalinity stands for, in whole ppm, or null when the
 * bicarbonate box already says so (within 5 %) or there is no alkalinity.
 *
 * In water as brewers use it the alkalinity is its bicarbonate, counted as
 * CaCO₃: 61.02 g of the one for 50.04 g of the other. Water reports often give
 * the alkalinity alone, and every calculation here reads the bicarbonate.
 */
export function bicarbonateOf(water: Pick<WaterProfileForm, 'bicarbonate' | 'total_alkalinity'>): number | null {
  const meant = (Number(water.total_alkalinity) || 0) * BICARBONATE_PER_CACO3
  if (meant <= 0 || Math.abs(meant - (Number(water.bicarbonate) || 0)) <= meant * 0.05) return null
  return Math.round(meant)
}

/** What its sulfate and chloride mean for the beer, as the list groups it. */
export const waterProfileCharacter = (water: WaterIons) =>
  ({
    crisp: tx('Hoppy/Bitter (High Sulfate)'),
    balanced: tx('Balanced'),
    round: tx('Malty/Sweet (High Chloride)'),
    little: tx('Too little sulfate and chloride to taste.'),
  })[sulfateBalance(water) ?? 'balanced']
