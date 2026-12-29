/**
 * The boil schedule: the additions of the boil by brew day's own rule
 * (`brewDayBoilAdditions`), so the two pages cannot differ: grouped by minute,
 * latest first, and before them what has no minute -- what nobody gave a time,
 * the first wort hops and the sugar. Moved out of `useBatchIngredientRows.ts` (#66).
 */
import { computed, type ComputedRef, type Ref } from 'vue'
import { brewDayBoilAdditions, groupBoilAdditions, type BoilAddition } from '@/composables/brewDay'
import type { BoilScheduleGroup, BoilScheduleItem, FermentablePlanningRow, HopPlanningRow, MiscPlanningRow } from './types'

const itemOf = ({ key, name, amount, time, firstWort, sugar, afterBoil }: BoilAddition): BoilScheduleItem => ({
  kind: key.split('-')[0] as BoilScheduleItem['kind'],
  time,
  tooltip: `${name} ${amount}`,
  ...(firstWort && { firstWort }),
  ...(sugar && { sugar }),
  ...(afterBoil && { afterBoil }),
})

export function boilSchedule(
  hops: ComputedRef<HopPlanningRow[]>,
  miscs: ComputedRef<MiscPlanningRow[]>,
  fermentables: Ref<FermentablePlanningRow[]>
) {
  const additions = computed(() => brewDayBoilAdditions(hops.value, miscs.value, fermentables.value))

  const boilScheduleGroups = computed<BoilScheduleGroup[]>(() =>
    groupBoilAdditions(additions.value).map(({ time, items }) => ({ time, items: items.map(itemOf) }))
  )
  const boilScheduleBefore = computed(() => additions.value.filter((a) => a.time === null).map(itemOf))

  return { boilScheduleGroups, boilScheduleBefore }
}
