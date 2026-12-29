/**
 * The mash and sparge water on brew day (#280): the litres of the planning
 * page's Water card, worked out the same way (`plannedWater`).
 */
import { boilLength, type BrewDayWorkflowBatch } from '@/composables/brewDay'
import type { PlanningLossProfile } from '@/composables/useBatchEquipmentSelection'
import {
  plannedLosses,
  plannedWater,
  typedFigures,
  typedForAnotherSize,
  type PlannedWater,
} from '@/composables/useBatchWaterVolumes'

export interface BrewDayWater extends PlannedWater {
  /** The brewer typed the litres in planning. */
  typed: boolean
  /** The batch size they were typed for, when it is another one now. */
  typedForL: number | null
  /** Of the litres worked out, those left behind in the mash tun (#310). */
  mashTunLossL: number
  /** Without a size, only the mash water is known. */
  sizeMissing: boolean
  /** The recipe has no boil time: the usual hour is counted. */
  boilAssumed: boolean
}

export function brewDayWater(
  batch: BrewDayWorkflowBatch | null | undefined,
  equipment: PlanningLossProfile | null
): BrewDayWater {
  const typed = typedFigures(batch?.water_plan)
  const size = Number(batch?.batch_size) > 0 ? Number(batch?.batch_size) : null
  // The losses are the pot's: until it is loaded, the sparge is not known.
  const potMissing = Boolean(batch?.equipment_id) && !equipment
  const boil = boilLength(batch?.recipe?.boil_time)
  const losses = plannedLosses(equipment, typed)
  const grainKg = (batch?.inventory_fermentables ?? []).reduce(
    (total, line) => total + (line.mashed === false ? 0 : Number(line.amount) || 0), 0
  )
  const water = plannedWater(
    {
      batchSizeL: potMissing ? null : size,
      grainKg,
      boilMinutes: boil.minutes,
      ...losses,
    },
    typed
  )
  // A total the brewer typed is theirs, whatever stays behind.
  const totalTyped = typed.sparge_water_l !== undefined || typed.total_water_l !== undefined
  return {
    ...water,
    typed: [typed.mash_water_l, typed.sparge_water_l, typed.total_water_l].some((litres) => litres !== undefined),
    mashTunLossL: grainKg > 0 && water.totalWater !== null && !totalTyped ? losses.mashTunLossL : 0,
    typedForL: typedForAnotherSize(typed, size),
    sizeMissing: size === null,
    boilAssumed: boil.assumed,
  }
}
