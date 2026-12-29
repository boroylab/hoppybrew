/**
 * The Boil card's data (#66): the boil length, the additions and when each is
 * due, the timeline, and the whirlpool/hopstand after the boil.
 *
 * Extracted from BrewDayWorkflow.vue. Called from the workflow's setup: the
 * alarms read `additionDue` every second whether the card is open or not, and
 * the whirlpool boxes keep their typed text while the card is collapsed.
 */
import { computed, ref, type Ref } from 'vue'
import { useBrewDayNumberBox } from '@/composables/useBrewDayNumberBox'
import {
  boilAdditionLeftPct,
  boilLength,
  brewDayBoilAdditions,
  brewDayMashAdditions,
  brewDayWhirlpoolHops,
  groupBoilAdditions,
  type BrewDayBatchSource,
  type BrewDayFermentableLine,
  type BrewDayHopLine,
  type BrewDayMiscLine,
  type BrewDayState,
} from '@/composables/brewDay'

export interface BrewDayBoilClock {
  boilElapsedSec: Ref<number | null>
  boilElapsedMin: Ref<number | null>
}

export type WhirlpoolField = 'whirlpoolTargetTemp' | 'whirlpoolActualTemp' | 'whirlpoolMinutes'

export function useBrewDayBoil(
  batch: BrewDayBatchSource,
  state: BrewDayState,
  hops: Ref<BrewDayHopLine[]>,
  miscs: Ref<BrewDayMiscLine[]>,
  clock: BrewDayBoilClock,
  fermentables: Ref<BrewDayFermentableLine[]> = ref([])
) {
  // The recipe owns the boil time. An equipment profile stopped carrying one in
  // #451 (`equipment.boil_time` was a copy of the recipe's on every row), so the
  // fallback that read it here is gone rather than left reading `undefined`.
  const boil = computed(() => boilLength(batch()?.recipe?.boil_time))
  const boilTime = computed(() => boil.value.minutes)
  const boilTimeAssumed = computed(() => boil.value.assumed)
  const boilAdditions = computed(() => brewDayBoilAdditions(hops.value, miscs.value, fermentables.value))
  const boilAdditionGroups = computed(() => groupBoilAdditions(boilAdditions.value))

  const mashAdditions = computed(() => brewDayMashAdditions(hops.value, miscs.value))

  // An addition is "due" once its add-point (boilTime − time minutes) has elapsed;
  // one without a time never is, so it neither lights up nor rings. Nor does
  // anything in a brew without a boil.
  function additionDue(time: number | null): boolean {
    if (time === null || !boilTime.value || clock.boilElapsedSec.value == null) return false
    return clock.boilElapsedSec.value >= (boilTime.value - time) * 60
  }
  const boilProgressPct = computed(() => {
    const elapsedMin = clock.boilElapsedMin.value
    if (elapsedMin == null || !boilTime.value) return null
    return Math.max(0, Math.min(100, (elapsedMin / boilTime.value) * 100))
  })
  const additionLeftPct = (time: number) => boilAdditionLeftPct(time, boilTime.value)

  // ── Whirlpool / hopstand (after the boil) ──────────────────────────────────
  // Stop the boil, drop to the target temp, add the aroma hops, recirculate.
  const whirlpoolHops = computed(() => brewDayWhirlpoolHops(hops.value))
  // String-backed boxes so partial decimals stay typeable. Looked up by field
  // name rather than passed in from the template: a ref named in a template is
  // unwrapped, so the handler used to receive the box's current text and threw
  // on `input.value = v` (#247).
  const whirlpoolBoxes = {
    whirlpoolTargetTemp: useBrewDayNumberBox(() => state.whirlpoolTargetTemp, (n) => (state.whirlpoolTargetTemp = n)),
    whirlpoolActualTemp: useBrewDayNumberBox(() => state.whirlpoolActualTemp, (n) => (state.whirlpoolActualTemp = n)),
    whirlpoolMinutes: useBrewDayNumberBox(() => state.whirlpoolMinutes, (n) => (state.whirlpoolMinutes = n)),
  }
  function onWhirlpoolField(field: WhirlpoolField, v: string) {
    whirlpoolBoxes[field].onInput(v)
  }

  return {
    boilTime,
    boilTimeAssumed,
    boilAdditions,
    boilAdditionGroups,
    mashAdditions,
    additionDue,
    boilProgressPct,
    additionLeftPct,
    whirlpoolHops,
    whirlpoolTargetInput: whirlpoolBoxes.whirlpoolTargetTemp.text,
    whirlpoolActualInput: whirlpoolBoxes.whirlpoolActualTemp.text,
    whirlpoolMinInput: whirlpoolBoxes.whirlpoolMinutes.text,
    onWhirlpoolField,
  }
}
