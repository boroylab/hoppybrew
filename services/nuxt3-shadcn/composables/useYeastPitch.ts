/**
 * How much yeast a wort needs, asked of `POST /api/calculators/yeast-starter`:
 * the Tools page, the recipe's dialog and the batch's yeast card (#261).
 *
 * `path` comes from the page, because the shared calculator contract names the
 * page that calls the endpoint and the backend's test checks that it does.
 */
import { computed } from 'vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { POSSIBLE, missingInput } from '@/composables/useCalculators'

/** An emptied number box is `''`, not a number. */
type BoxNumber = number | '' | null | undefined

export interface PitchQuestion {
  og: BoxNumber
  volume: BoxNumber
  rate: BoxNumber
  /** `YEAST_PACKS`, or a pack size the brewer typed. */
  pack: { yeast_form: 'dry' | 'liquid'; cells_per_package_billions?: BoxNumber }
  viability?: BoxNumber
}

export interface PitchAnswer {
  cells_needed_billions: number
  /** Sachets of dry yeast, or liquid packs pitched without a starter. */
  packages: number
  /** What grows one liquid pack to the count; 0 when none is needed. */
  starter_size_ml: number
  dry_yeast_g: number | null
  package_g: number | null
  gravity_plato: number
}

/** What each box is called on the page, for "Enter ... to get a result". */
export interface PitchLabels {
  og: string
  volume: string
  rate?: string
  cells?: string
  viability?: string
}

export function useYeastPitch(path: string, labels: PitchLabels, question: () => PitchQuestion, wanted: () => boolean = () => true) {
  const missing = computed(() => {
    const { og, volume, rate, pack, viability } = question()
    const fields: Record<string, unknown> = { [labels.og]: og, [labels.volume]: volume }
    if (labels.rate) fields[labels.rate] = rate
    if (labels.cells && pack.yeast_form === 'liquid') fields[labels.cells] = pack.cells_per_package_billions
    if (labels.viability) fields[labels.viability] = viability
    return missingInput(fields, {
      [labels.og]: POSSIBLE.wortGravity,
      [labels.volume]: POSSIBLE.volume,
      [labels.rate ?? '']: POSSIBLE.pitchRate,
      [labels.cells ?? '']: POSSIBLE.cellsPerPack,
      [labels.viability ?? '']: POSSIBLE.viability,
    })
  })
  const { result, loading, error } = useCalculatorRequest<PitchAnswer>(path, () => {
    if (!wanted() || missing.value) return null
    const { og, volume, rate, pack, viability } = question()
    return {
      og,
      volume_l: volume,
      yeast_age_months: 0,
      pitch_rate: rate,
      ...pack,
      ...(viability === undefined ? {} : { viability_pct: viability }),
    }
  })
  /** None while a box is empty: a figure is not shown for other inputs. */
  const answer = computed(() => (missing.value ? null : result.value))
  return { missing, answer, loading, error }
}
