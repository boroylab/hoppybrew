/**
 * Pure helpers of the Equipment Profiles page (pages/profiles/equipment/):
 * the row it lists, the new-profile form's starting values, and the figures
 * a card prints. Extracted from the page (#66) with the logic unchanged.
 *
 * The names carry `equipment`, because the top level of composables/ is
 * auto-imported and `litres` / `percent` would be too generic to share.
 */
import type { EquipmentMeasured } from '@/composables/brewVolumes'
import type { LearnedRamps } from '@/composables/brewDayMash'
import { blankNumbersToNull } from '@/lib/blankNumbers'
import { pickWriteFields } from '@/composables/writePayload'

export interface EquipmentProfileRow {
  id: number
  name: string
  notes?: string
  // A whole number: the API takes an integer, so "v1.0" was a 422 (#626).
  version?: number | null

  // What the vessel holds (#451). The defining number of a pot: a 70 L
  // kettle takes up to 70 L, whatever size batch goes in it. `batch_size`,
  // `boil_size` and `boil_time` used to live here and described the recipe,
  // which is what made this page list 40 near-identical copies of 5 pots.
  max_volume: number | null
  tun_volume: number | null

  // Loss calculations
  trub_chiller_loss: number
  /** Noted by an import or an older form, and counted nowhere (#310). */
  lauter_deadspace?: number | null
  /** What stays behind in the mash tun and never reaches the kettle. */
  mash_tun_loss?: number | null
  // Kept as they were stored; no form asks for them, because nothing in the
  // app works with them (#310). The same goes for the two marked below.
  top_up_water?: number | null
  top_up_kettle?: number | null

  // Efficiency
  hop_utilization?: number | null // stored, not asked for
  brewhouse_efficiency?: number | null
  mash_efficiency?: number | null
  calc_boil_volume?: boolean | null // stored, not asked for

  // Physical properties
  tun_weight: number
  tun_specific_heat: number
  evap_rate: number

  // Display settings
  display_tun_volume?: string
  display_tun_weight?: string
  display_tun_specific_heat?: string
  display_top_up_water?: string
  display_top_up_kettle?: string
  display_trub_chiller_loss?: string
  display_lauter_deadspace?: string

  // What brews on this gear actually measured (#457): read-only, worked out
  // by the server from the brew-day volumes of recent batches on it. Not a
  // setting: the saves leave it out (pickWriteFields), the server takes none.
  measured_from_brews?: EquipmentMeasured

  /** The ramps brew days taught it; only the brew day writes them (`foldLearnedRamps`). */
  heat_profile?: { ramps?: LearnedRamps | null } | null
}

/** The new-profile form as it opens, and as it is reset after a create. */
export const newEquipmentProfileForm = (): Partial<EquipmentProfileRow> => ({
  name: '',
  notes: '',
  max_volume: null,
  tun_volume: 30,
  trub_chiller_loss: 1.3,
  // Empty until the brewer knows it: it goes into the water plan (#310).
  mash_tun_loss: null,
  tun_weight: 5,
  tun_specific_heat: 0.38,
  evap_rate: 8,
})

/**
 * The number boxes of the new-profile and edit forms. A box that was cleared
 * holds "", and is sent as null -- "not set" -- rather than refused (#626).
 */
export const EQUIPMENT_NUMBER_KEYS = [
  'version',
  'max_volume',
  'tun_volume',
  'trub_chiller_loss',
  'mash_tun_loss',
  'brewhouse_efficiency',
  'mash_efficiency',
  'tun_weight',
  'tun_specific_heat',
  'evap_rate',
] as const satisfies readonly (keyof EquipmentProfileRow)[]

/**
 * What a create, an edit or a duplicate sends for `row`: the settings only
 * (not the id or the measured figures, #430), with empty number boxes as
 * null (#626).
 */
export const equipmentWriteBody = (row: Partial<EquipmentProfileRow>) =>
  pickWriteFields(
    blankNumbersToNull(row, EQUIPMENT_NUMBER_KEYS),
    'EquipmentProfileBase'
  )

/**
 * The biggest batch this pot can finish, in litres (#451).
 *
 * Capacity is what the vessel holds; what comes out of it is less, by
 * whatever stays behind in the trub and in the mash tun. So a 70 L
 * kettle with 1 L of trub loss gives at most 69 L of beer, and the number
 * worth telling a brewer is that one.
 *
 * Returns null when the capacity is unknown rather than inventing a number
 * from the losses alone -- a pot nobody has measured reads "not set".
 */
export const equipmentUsableVolume = (equipment: EquipmentProfileRow) => {
  if (equipment.max_volume === null || equipment.max_volume === undefined) {
    return null
  }
  const losses =
    (equipment.trub_chiller_loss || 0) + (equipment.mash_tun_loss || 0)
  return Math.max(0, equipment.max_volume - losses)
}

/**
 * The litres of dead space to point at (#310): noted on the profile, while
 * nobody has said whether they stay behind. Null when there is nothing to say.
 */
export const equipmentNotedDeadSpace = (equipment: Partial<EquipmentProfileRow>) => {
  const loss: unknown = equipment.mash_tun_loss
  const answered = loss !== null && loss !== undefined && loss !== ''
  return !answered && (equipment.lauter_deadspace ?? 0) > 0 ? equipment.lauter_deadspace! : null
}

/** A number with at most one decimal, or a dash when there is none. */
export const equipmentLitres = (value: number | null | undefined) =>
  value === null || value === undefined
    ? '--'
    : `${Math.round(value * 10) / 10} L`

/** The same, as a percentage. A missing rate is "--", never 0. */
export const equipmentPercent = (
  value: number | null | undefined,
  suffix = ''
) =>
  value === null || value === undefined
    ? '--'
    : `${Math.round(value * 10) / 10}%${suffix}`
