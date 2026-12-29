/**
 * The batch planning Water card: mash / sparge / total water and the loss
 * parameters they are worked out from.
 *
 * What the brewer types is saved with the batch (`water_plan`, #280), and only
 * that: every other figure is worked out around it, from the grain, the size
 * and the equipment as they are now. `plannedWater` is that sum, for the brew
 * day as well (`useBrewDayWater`), so the two pages show the same litres.
 *
 * Where the loss figures come from (#457): each of evaporation, trub loss and
 * grain absorption is taken from the pot's measured brews first, then from
 * the profile if a value above 0 was typed, then from a default -- see
 * `planningLosses`. `lossSources` says which, for the card to show.
 *
 * The evaporation base (#457): a measured %/h is worked out in
 * `services/backend/modules/brew_losses.py` as
 *
 *     (pre-boil L - post-boil L) / pre-boil L x 100 / boil hours
 *
 * i.e. as a share of the **pre-boil** volume. This planner used to multiply
 * the rate by the *batch size* (the volume into the fermenter), which is a
 * smaller base, so a measured rate fed back in planned too little
 * evaporation -- 0.6 L short on a 52 L, 60 min brew at 8.5 %/h (the worked
 * example in `useBatchWaterVolumes.spec.ts`). The plan below runs the same
 * definition backwards (`planWaterVolumes`).
 */
import { computed, reactive, ref, watch, type Ref } from 'vue'
import {
  lossSourceLabel,
  planningLosses,
  type LossSource,
  type PlanningFigure,
  type PlanningLossProfile,
} from '@/composables/useBatchEquipmentSelection'
import { tx } from '@/lib/translate'

/** The part of an equipment profile the loss parameters start from. */
export type WaterVolumesEquipment = PlanningLossProfile

/** L/kg, when nothing else is typed. */
export const DEFAULT_MASH_THICKNESS = 2.5

/** `batch.water_plan`: what the brewer typed, and nothing that was worked out. */
export interface TypedWaterPlan {
  mash_water_l?: number
  sparge_water_l?: number
  total_water_l?: number
  /** The batch size the litres above were typed for. */
  batch_size_l?: number
  mash_thickness_l_per_kg?: number
  grain_absorption_l_per_kg?: number
  evap_rate_pct_per_h?: number
  trub_loss_l?: number
}
type PlanKey = keyof TypedWaterPlan
const LITRES = ['mash_water_l', 'sparge_water_l', 'total_water_l'] as const
const LOSSES = [
  'mash_thickness_l_per_kg', 'grain_absorption_l_per_kg', 'evap_rate_pct_per_h', 'trub_loss_l',
] as const

/** The figures of a stored plan, or of boxes one of which may be empty. */
export function typedFigures(plan: unknown): TypedWaterPlan {
  const from = (plan ?? {}) as Record<string, unknown>
  const has = (key: string) => from[key] !== '' && from[key] != null && Number.isFinite(Number(from[key]))
  const keys: PlanKey[] = [...LITRES, ...LOSSES].filter(has)
  if (LITRES.some(has) && has('batch_size_l')) keys.push('batch_size_l')
  return Object.fromEntries(keys.map((key) => [key, Number(from[key])]))
}

export interface WaterPlanInputs {
  /** Into the fermenter, litres. */
  batchSizeL: number
  /** Mashed grain, kg. */
  grainKg: number
  boilMinutes: number
  /** L/kg */
  mashThickness: number
  /** L/kg of grain lost in the mash. */
  grainAbsorption: number
  /** L left behind in the mash tun, when they are not in the figure above (#310). */
  mashTunLossL?: number
  /** % of the pre-boil volume per hour. */
  evapRatePctPerHour: number
  /** L between the end of the boil and the fermenter. */
  trubLossL: number
}

export interface WaterPlan {
  mashWater: number
  spargeWater: number
  totalWater: number
  /** L that stay in the mash: in the grain and in the tun. */
  mashLoss: number
  preBoilVolume: number
  evaporationLoss: number
  postBoilVolume: number
  /** Into the fermenter, if the water is as planned. */
  fermenterVolume: number
}

/**
 * The share of the pre-boil volume left after the boil. Never below 10 %, so
 * an absurd rate x length (30 %/h for 4 h) plans a huge pre-boil rather than
 * dividing by zero or going negative.
 */
function keptThroughBoil(evapRatePctPerHour: number, boilMinutes: number): number {
  const evaporated = (evapRatePctPerHour / 100) * (boilMinutes / 60)
  return Math.max(1 - evaporated, 0.1)
}

/** What stays in the mash, L. Without grain nothing is lautered. */
const mashLossOf = (p: Pick<WaterPlanInputs, 'grainKg' | 'grainAbsorption' | 'mashTunLossL'>) =>
  p.grainKg > 0 ? p.grainKg * p.grainAbsorption + (p.mashTunLossL ?? 0) : 0

/**
 * The water needed for a batch, unrounded. The brew-day chain backwards:
 *
 *   fermenter = batch size
 *   post-boil = fermenter + trub loss
 *   pre-boil  = post-boil / (1 - rate x hours)    -- rate is a share of pre-boil
 *   water in  = pre-boil + grain kg x absorption + mash tun loss
 *   mash      = grain kg x thickness; sparge = the rest (never below 0)
 *
 * So the figures one brew measured, fed back in, give back that brew's
 * volumes (see the worked example in `useBatchWaterVolumes.spec.ts`).
 */
export function planWaterVolumes(p: WaterPlanInputs): WaterPlan {
  const postBoilVolume = p.batchSizeL + p.trubLossL
  const preBoilVolume = postBoilVolume / keptThroughBoil(p.evapRatePctPerHour, p.boilMinutes)
  const evaporationLoss = preBoilVolume - postBoilVolume
  const mashLoss = mashLossOf(p)
  const mashWater = p.grainKg * p.mashThickness
  const spargeWater = Math.max(0, preBoilVolume + mashLoss - mashWater)
  const totalWater = mashWater + spargeWater
  return {
    mashWater,
    spargeWater,
    totalWater,
    mashLoss,
    preBoilVolume,
    evaporationLoss,
    postBoilVolume,
    fermenterVolume: fermenterVolumeFromWater(totalWater, p),
  }
}

/** Into the fermenter from a given total water: the same chain forwards. */
export function fermenterVolumeFromWater(
  totalWater: number,
  p: Omit<WaterPlanInputs, 'batchSizeL' | 'mashThickness'>
): number {
  const preBoil = totalWater - mashLossOf(p)
  const postBoil = preBoil * keptThroughBoil(p.evapRatePctPerHour, p.boilMinutes)
  return postBoil - p.trubLossL
}

/** The litres to plan with; null for what cannot be known without a batch size. */
export interface PlannedWater {
  mashWater: number
  spargeWater: number | null
  totalWater: number | null
}

const oneDecimal = (litres: number) => parseFloat(litres.toFixed(1))

/**
 * The litres on the card and on brew day: what the brewer typed, and the rest
 * worked out around it.
 *
 * - The mash water typed: the total stays as needed, the sparge is the rest.
 * - The sparge typed: the total is mash plus sparge.
 * - The total typed: mash and sparge share it as they would share the needed
 *   total, unless the mash water was typed too.
 */
export function plannedWater(
  p: Omit<WaterPlanInputs, 'batchSizeL'> & { batchSizeL: number | null },
  typed: TypedWaterPlan = {}
): PlannedWater {
  const byGrain = oneDecimal(p.grainKg * p.mashThickness)
  let needed: number | null = null
  if (p.batchSizeL) {
    const plan = planWaterVolumes({ ...p, batchSizeL: p.batchSizeL })
    needed = oneDecimal(plan.preBoilVolume + plan.mashLoss)
  }
  let mashWater = typed.mash_water_l ?? byGrain
  if (typed.sparge_water_l !== undefined) {
    const spargeWater = typed.sparge_water_l
    return { mashWater, spargeWater, totalWater: oneDecimal(mashWater + spargeWater) }
  }
  const totalWater = typed.total_water_l ?? (needed === null ? null : Math.max(needed, mashWater))
  if (totalWater === null) return { mashWater, spargeWater: null, totalWater }
  if (typed.mash_water_l === undefined && typed.total_water_l !== undefined) {
    mashWater = needed === null
      ? Math.min(byGrain, totalWater)
      : oneDecimal((totalWater * byGrain) / Math.max(needed, byGrain))
  }
  return { mashWater, spargeWater: oneDecimal(Math.max(0, totalWater - mashWater)), totalWater }
}

/** The losses to plan with: typed on the card, else the pot's (`planningLosses`). */
export function plannedLosses(equipment: PlanningLossProfile | null | undefined, typed: TypedWaterPlan = {}) {
  const pot = planningLosses(equipment)
  return {
    mashThickness: typed.mash_thickness_l_per_kg || DEFAULT_MASH_THICKNESS,
    grainAbsorption: typed.grain_absorption_l_per_kg ?? pot.grainAbsorption.value,
    mashTunLossL: pot.mashTunLossL,
    evapRatePctPerHour: typed.evap_rate_pct_per_h ?? pot.evapRate.value,
    trubLossL: typed.trub_loss_l ?? pot.trubLoss.value,
  }
}

/** The size the litres were typed for, when the batch has another one now. */
export function typedForAnotherSize(typed: TypedWaterPlan, batchSizeL: number | null): number | null {
  const size = typed.batch_size_l
  return size && batchSizeL && Math.abs(size - batchSizeL) > 0.05 ? size : null
}

/** Where one loss figure on the card came from. */
export interface LossSourceInfo {
  /** `edited` once the brewer has typed over the figure on the card. */
  source: LossSource | 'edited'
  brews: number
  /** "measured over 3 brews", "from profile", "default", "edited here". */
  label: string
}

export interface WaterVolumesInputs {
  /** Grain in the mash, kg; 0 when nothing is mashed. */
  mashedGrainKg: () => number
  /** Boil length in minutes. */
  boilTime: Ref<number>
  /** Target batch size in litres; null when the batch has none. */
  batchSize: Ref<number | null>
  equipment: Ref<WaterVolumesEquipment | null>
  /** The batch has equipment that is not loaded: its losses, and what rests on them, are not known (#358). */
  equipmentMissing?: () => boolean
  /** The batch, for what was typed on it before. */
  batch: () => { id?: unknown; water_plan?: unknown } | null | undefined
  /** Save what is typed now; null when nothing is. */
  save: (plan: TypedWaterPlan | null) => void
}

export function useBatchWaterVolumes(inputs: WaterVolumesInputs) {
  const { mashedGrainKg, boilTime, batchSize, equipment, batch, save } = inputs

  // What the boxes hold that was typed; '' is a box being emptied.
  const typed = ref<Partial<Record<PlanKey, number | ''>>>({})
  const figures = computed(() => typedFigures(typed.value))
  const saved = computed(() => typedFigures(batch()?.water_plan))

  const text = (plan: TypedWaterPlan) => JSON.stringify(plan)
  /** The plans sent off that the batch has not come back with. */
  let underWay: string[] = []
  // The batch was saved here or on another device, or is another one. What is
  // being typed at that moment stays, and so does what is still being saved.
  watch(
    [() => batch()?.id, () => text(saved.value)],
    ([id, savedNow], [idBefore, savedBefore]) => {
      underWay = id === idBefore ? underWay.slice(underWay.lastIndexOf(savedNow) + 1) : []
      const untouched = text(figures.value) === savedBefore && !underWay.length
      if (id !== idBefore || untouched) typed.value = { ...saved.value }
    }
  )
  typed.value = { ...saved.value }

  const potMissing = () => inputs.equipmentMissing?.() ?? false
  const planInputs = computed(() => ({
    // As on brew day (`brewDayWater`): without the pot, only the mash water is known.
    batchSizeL: potMissing() ? null : batchSize.value || null,
    grainKg: mashedGrainKg(),
    boilMinutes: boilTime.value,
    ...plannedLosses(equipment.value, figures.value),
  }))
  const water = computed(() => plannedWater(planInputs.value, figures.value))

  /** A box: what is typed in it, else the figure worked out for it. */
  const box = (key: PlanKey, workedOut: () => number | null, onType?: () => void) =>
    computed<number | null>({
      get: () => {
        const own = typed.value[key]
        return own === '' ? null : own ?? workedOut()
      },
      set: (value) => {
        typed.value = { ...typed.value, [key]: value ?? '' }
        onType?.()
      },
    })

  let lastTyped: PlanKey | null = null
  const litres = (key: (typeof LITRES)[number], workedOut: () => number | null, instead?: PlanKey) =>
    box(key, workedOut, () => {
      lastTyped = key
      const next = { ...typed.value }
      if (instead && next[key] !== '') delete next[instead]
      if (batchSize.value) next.batch_size_l = batchSize.value
      else delete next.batch_size_l
      typed.value = next
    })
  const waterValues = reactive({
    mashWater: litres('mash_water_l', () => water.value.mashWater),
    spargeWater: litres('sparge_water_l', () => water.value.spargeWater, 'total_water_l'),
    totalWater: litres('total_water_l', () => water.value.totalWater, 'sparge_water_l'),
  })
  /** One of the pot's losses; none while the pot is not here. */
  const loss = (figure: 'grainAbsorption' | 'evapRate' | 'trubLoss') =>
    () => (potMissing() ? null : planningLosses(equipment.value)[figure].value)
  const waterLossParams = reactive({
    /** L/kg */
    mashThickness: box('mash_thickness_l_per_kg', () => DEFAULT_MASH_THICKNESS),
    /** L/kg */
    grainAbsorption: box('grain_absorption_l_per_kg', loss('grainAbsorption')),
    /** % of pre-boil per hour */
    evapRate: box('evap_rate_pct_per_h', loss('evapRate')),
    /** L */
    trubLoss: box('trub_loss_l', loss('trubLoss')),
  })

  // A figure the brewer typed over on the card is theirs, not the pot's.
  function sourceOf(figure: PlanningFigure, key: PlanKey): LossSourceInfo {
    if (figures.value[key] !== undefined) return { source: 'edited', brews: 0, label: tx('edited here') }
    return { source: figure.source, brews: figure.brews, label: lossSourceLabel(figure) }
  }
  const lossSources = computed(() => {
    if (potMissing()) return {}
    const pot = planningLosses(equipment.value)
    return {
      evapRate: sourceOf(pot.evapRate, 'evap_rate_pct_per_h'),
      trubLoss: sourceOf(pot.trubLoss, 'trub_loss_l'),
      grainAbsorption: sourceOf(pot.grainAbsorption, 'grain_absorption_l_per_kg'),
      // Without a mash nothing stays in the tun.
      mashTunLoss: mashedGrainKg() > 0 && (pot.mashTunLossL || pot.mashTunLossMeasured)
        ? { litres: pot.mashTunLossL, measured: pot.mashTunLossMeasured }
        : undefined,
    }
  })

  /** Into the fermenter with this water; null while the total is not known. */
  const estimatedFinalVolume = computed(() => {
    const { totalWater } = water.value
    if (totalWater === null || potMissing()) return null
    return Math.max(0, fermenterVolumeFromWater(totalWater, planInputs.value)).toFixed(1)
  })

  /** Whose the figures are, for the card to say. */
  const waterNote = computed(() => {
    const typedKeys = Object.keys(figures.value)
    return {
      typed: LITRES.some((key) => typedKeys.includes(key)) ? 'litres' as const
        : typedKeys.length ? 'losses' as const : null,
      saved: text(figures.value) === text(saved.value),
      typedForL: typedForAnotherSize(figures.value, batchSize.value),
      sizeMissing: !batchSize.value,
    }
  })

  /** A box was left: save what is typed. An emptied one is worked out again. */
  function saveWater() {
    const plan = typedFigures(typed.value)
    // More in the mash than in all: the one typed last counts.
    if ((plan.mash_water_l ?? 0) > (plan.total_water_l ?? Infinity)) {
      delete plan[lastTyped === 'total_water_l' ? 'mash_water_l' : 'total_water_l']
    }
    typed.value = { ...plan }
    // The batch may not have the plan sent a moment ago yet.
    if (text(plan) === text(saved.value) && !underWay.length) return
    underWay.push(text(plan))
    save(Object.keys(plan).length ? plan : null)
  }

  /** Back to the figures worked out. */
  function resetWater() {
    typed.value = {}
    saveWater()
  }

  return {
    waterLossParams,
    lossSources,
    waterValues,
    waterNote,
    estimatedFinalVolume,
    saveWater,
    resetWater,
  }
}
