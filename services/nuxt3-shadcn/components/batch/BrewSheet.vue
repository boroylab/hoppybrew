<script setup lang="ts">
/**
 * The paper of "Print Brew Sheet" (#467): it reads the mash steps, the
 * equipment and the fermentation plan, opens the browser's print window and is
 * gone after it. On the screen nothing shows; on paper it is all there is.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { wortRecipeStats } from '@/composables/batchPlanningPhase/ingredients'
import { restoreBrewDayState } from '@/composables/brewDay'
import { pitchingRange } from '@/composables/brewDayPitching'
import { brewDayWater } from '@/composables/brewDayWater'
import type { FermentationPlan } from '@/composables/fermentationSeries/plan'
import { numberOrDash } from '@/composables/numberOrDash'
import { batchDisplayName, titleIsRecipeName } from '@/composables/useBatchLabel'
import type { Batch } from '@/composables/useBatches'
import { useBrewDayMash } from '@/composables/useBrewDayMash'
import { colourUnitLabel, useColourUnit } from '@/composables/useColourUnit'
import { useFermentationReadings } from '@/composables/useFermentationReadings'
import { beverageHasFigure } from '@/lib/beverageTypes'
import { brewSheetSections } from '@/lib/brewSheet'
import { ebcToSrmOrNull, storedColourIn } from '@/lib/colour'
import { formatDate } from '@/lib/dates'
import { decimalMark } from '@/lib/numbers'
import { plannedRecipe } from '@/lib/plannedFigures'
import { tx } from '@/lib/translate'

const props = defineProps<{ batch: Batch }>()
const emit = defineEmits<{ done: [] }>()

// Its own copy, only read: nothing here is saved.
const state = reactive(restoreBrewDayState((props.batch as { brew_day_state?: unknown }).brew_day_state))
const mash = useBrewDayMash(() => props.batch, state)
const planStart = ref<number | null>(null)

const title = computed(() => batchDisplayName(props.batch) ?? tx('Batch'))
const about = computed(() => [
  props.batch.batch_number ? tx('Batch #{0}', [props.batch.batch_number]) : '',
  titleIsRecipeName(props.batch) ? '' : props.batch.recipe?.name,
  props.batch.recipe?.style_name,
  props.batch.brew_date ? formatDate(props.batch.brew_date) : '',
  props.batch.batch_size ? `${decimalMark(props.batch.batch_size)} L` : '',
  mash.equipment.value?.name,
].filter(Boolean).join(' · '))

const colourUnit = useColourUnit()
const figures = computed(() => {
  const { og, fg, abv, ibu, color } = wortRecipeStats(plannedRecipe(props.batch))
  const type = props.batch.beverage_type
  const colour = storedColourIn(ebcToSrmOrNull(color), colourUnit.value)
  return [
    ['OG', numberOrDash(og, 3, '')],
    ['FG', numberOrDash(fg, 3, '')],
    ['ABV', abv == null ? '' : `${numberOrDash(abv, 1)} %`],
    ['IBU', beverageHasFigure(type, 'ibu') ? numberOrDash(ibu, 0, '') : ''],
    [colourUnitLabel(colourUnit.value), beverageHasFigure(type, 'colour') ? numberOrDash(colour, 0, '') : ''],
  ].filter(([, value]) => value).map(([label, value]) => `${label} ${decimalMark(value)}`).join(' · ')
})

const sections = computed(() => brewSheetSections(props.batch, {
  state,
  mashSteps: mash.mashSteps.value,
  mashProblem: mash.mashProblem.value,
  mashEndMin: mash.plannedMashEndMin.value,
  learnedRamps: mash.learnedRamps.value,
  water: brewDayWater(props.batch, mash.equipment.value),
  pitching: pitchingRange(props.batch.inventory_yeasts ?? [], planStart.value),
}))

const { getFermentationPlan } = useFermentationReadings()
async function loadPlanStart() {
  if (!props.batch.fermentation_profile_id && !props.batch.fermentation_plan) return
  // Without an answer the general figure stands, and is said to be one.
  const plan = await getFermentationPlan<Partial<FermentationPlan> | null>(props.batch.id).catch(() => null)
  planStart.value = plan?.steps?.[0]?.temperature_c ?? null
}

let gone = false
const done = () => emit('done')
onMounted(async () => {
  await Promise.all([mash.loadMashSteps(), mash.loadEquipment(), loadPlanStart()])
  await nextTick()
  if (gone) return
  window.addEventListener('afterprint', done, { once: true })
  window.print()
})
onBeforeUnmount(() => {
  gone = true
  window.removeEventListener('afterprint', done)
})
</script>

<template>
  <Teleport to="body">
    <article class="brew-sheet hidden bg-white text-black print:block" data-testid="brew-sheet">
      <h1 class="text-xl font-bold [overflow-wrap:anywhere]">{{ title }}</h1>
      <p class="text-sm">{{ about }}</p>
      <p class="text-sm font-medium">{{ figures }}</p>

      <section v-for="section in sections" :key="section.title" class="mt-3 break-inside-avoid text-sm">
        <h2 class="border-b border-black font-semibold">{{ section.title }}</h2>
        <p v-for="note in section.notes" :key="note" class="pt-1 text-xs">{{ note }}</p>
        <table v-if="section.lines.length" class="w-full">
          <tbody>
            <tr v-for="(line, i) in section.lines" :key="i" class="border-b border-black/30 align-top">
              <!-- A box to tick with a pen. -->
              <td class="w-6 py-1"><span class="mt-0.5 block h-3.5 w-3.5 border border-black" /></td>
              <td v-if="section.lines.some((one) => one.when)" class="w-36 py-1 pr-3 tabular-nums">{{ line.when }}</td>
              <td class="py-1 pr-3 [overflow-wrap:anywhere]">{{ line.name }}</td>
              <td class="whitespace-nowrap py-1 text-right font-medium tabular-nums">{{ line.amount }}</td>
            </tr>
          </tbody>
        </table>
      </section>
    </article>
  </Teleport>
</template>

<style>
@media print {
  body:has(> .brew-sheet) {
    background: white;
  }

  body:has(> .brew-sheet) > :not(.brew-sheet) {
    display: none !important;
  }
}
</style>
