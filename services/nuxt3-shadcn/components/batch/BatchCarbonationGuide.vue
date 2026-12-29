<template>
  <!-- A section of the conditioning page's Setup view, not a card of its
       own: the page is one header and one view. -->
  <section class="space-y-4" data-testid="carbonation-guide">
    <div>
      <h3 class="text-sm font-semibold">Carbonating in the keg</h3>
      <p class="text-xs text-muted-foreground">
        The pressure to set on the regulator and the temperature to keep the
        kegs at.
      </p>
    </div>
    <div class="grid gap-4 sm:grid-cols-2">
      <div class="space-y-1">
        <Label for="guide-volumes">Target carbonation (volumes of CO2)</Label>
        <Input
          id="guide-volumes"
          v-model="volumesText"
          type="number"
          inputmode="decimal"
          step="0.1"
          min="1"
          max="6"
          class="h-11"
          :disabled="!canWrite"
          data-testid="guide-volumes"
        />
        <p class="text-xs text-muted-foreground" data-testid="guide-volumes-hint">
          {{ volumesHint }}
        </p>
      </div>
      <div class="space-y-1">
        <Label for="guide-temp">Keg temperature (°C)</Label>
        <Input
          id="guide-temp"
          v-model="tempText"
          type="number"
          inputmode="decimal"
          step="0.5"
          class="h-11"
          :disabled="!canWrite"
          data-testid="guide-temp"
        />
        <p class="text-xs text-muted-foreground" data-testid="guide-temp-hint">
          {{ tempHint }}
        </p>
      </div>
    </div>

    <!-- The answer, in one sentence. Dimmed while a new one is on its way. -->
    <div
      class="rounded-lg border border-border bg-muted/30 p-4 text-sm transition-opacity"
      :class="loading ? 'opacity-60' : ''"
      data-testid="guide-answer"
    >
      <p v-if="sentence" class="font-medium">{{ sentence }}</p>
      <p v-else-if="error" class="text-destructive">{{ error }}</p>
      <p v-else class="italic text-muted-foreground">
        Fill in a target and a temperature to see the pressure.
      </p>
    </div>

    <div v-if="canWrite" class="flex flex-wrap items-center gap-3">
      <Button
        variant="outline"
        class="h-11 w-full sm:w-auto"
        :disabled="!canSave"
        data-testid="guide-save"
        @click="save"
      >
        <Icon name="mdi:content-save" class="mr-2 h-4 w-4" />
        {{ saving ? 'Saving...' : 'Save to batch' }}
      </Button>
      <span v-if="saveError" class="text-sm text-destructive" data-testid="guide-save-error">
        {{ saveError }}
      </span>
      <span
        v-else-if="savedNote"
        class="text-sm text-muted-foreground"
        data-testid="guide-saved"
      >
        Saved to this batch.
      </span>
    </div>

    <ul class="list-disc space-y-1 pl-5 text-xs text-muted-foreground" data-testid="guide-notes">
      <li>
        The regulator's gauge shows pressure above the air around it (gauge
        pressure). The figures here are gauge pressure too.
      </li>
      <li>
        A CO2 cylinder in the cold freezer shows a lower reading on its
        contents gauge: roughly {{ cylinderText(35, 40) }} near {{ temperatureText(3) }}, against
        about {{ cylinderText(57) }} at {{ temperatureText(20) }}. That is the cold, not an empty cylinder.
      </li>
      <li>
        Regulators can drift as they cool. Once everything is cold, check the
        output pressure again and reset it if it has moved.
      </li>
    </ul>
  </section>
</template>

<script setup lang="ts">
/**
 * The carbonation guide: for beer carbonating in kegs, the pressure to set
 * on the regulator and the temperature to hold.
 *
 * Shown in the conditioning page's Setup view for a kegged beer (or one not
 * recorded yet).
 * The target and the temperature start from the batch (its
 * `target_co2_volumes`, its `conditioning_temp_c` or `carb_temp_c`) and fall
 * back to the recipe style's usual level and 3 °C (`lib/carbonationGuide.ts`
 * has the table and the reasons). The pressure is asked of the backend's
 * carbonation calculator (`useCarbonationPressure`), so it is the same formula
 * the packaging sheet uses.
 *
 * One temperature for a kegged beer (2.3.0): the keg temperature here is the
 * conditioning temperature. "Save to batch" writes it to
 * `conditioning_temp_c` and to the packaging record's `carb_temp_c` (the
 * achieved CO2 is worked out from that one), and the target to
 * `target_co2_volumes`. A viewer sees the guide but cannot change or save
 * it: the API refuses a viewer's write, so the boxes are not offered.
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Icon } from '#components'
import { useBatches, type Batch } from '@/composables/useBatches'
import { useCarbonationPressure } from '@/composables/useCarbonationPressure'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { usePressureUnit } from '@/composables/usePressureUnit'
import { useTemperatureText } from '@/composables/useTemperatureText'
import { formatPressure, PSI_PER_BAR } from '@/lib/pressure'
import {
  formatVolumes,
  guideSentence,
  suggestedKegTemp,
  suggestedTarget,
} from '@/lib/carbonationGuide'
import { useBeverageNoun } from '@/composables/useBeverageNoun'
import { isWortBased } from '@/lib/beverageTypes'
import { changedElsewhereText } from '@/lib/changes'
import { tx } from '@/lib/translate'
import { askBeforeLeaving } from '@/lib/unsavedForms'

const props = defineProps<{ batch: Batch }>()
const { noun } = useBeverageNoun()

const { canWrite, load: loadCurrentUser } = useCurrentUser()
const { updateCarbonationPlan } = useBatches()
const temperatureText = useTemperatureText()
const pressureFirst = usePressureUnit()

const target = computed(() => suggestedTarget(props.batch))
const kegTemp = computed(() => suggestedKegTemp(props.batch))

// The boxes hold text, as typed. They start from the batch and follow it when
// it changes (a save, the conditioning sheet, another tab's refresh) -- unless
// the brewer is part way through changing them here.
/** A saved target as it was saved: rounded, the next save would change it. */
const volumesFromBatch = () =>
  target.value.source === 'batch' ? String(target.value.volumes) : formatVolumes(target.value.volumes)
const volumesText = ref(volumesFromBatch())
const tempText = ref(String(kegTemp.value.tempC))
const edited = ref(false)
// Set while the boxes are filled in from the batch, so that is not taken for
// typing. Cleared after the watchers below have run (they flush first).
let filling = false
watch([volumesText, tempText], () => {
  if (filling) return
  edited.value = true
  savedNote.value = false
})
watch(
  () => [target.value.volumes, kegTemp.value.tempC] as const,
  ([, temp]) => {
    if (edited.value) return
    filling = true
    volumesText.value = volumesFromBatch()
    tempText.value = String(temp)
    nextTick(() => (filling = false))
  }
)
/** The batch the boxes were filled from; only what differs from it is saved. */
let loaded = props.batch
watch(
  () => props.batch,
  (batch) => {
    if (!edited.value || batch.id !== loaded.id) loaded = batch
  }
)
// Another batch in the same (kept-alive) page: start again from its record.
watch(
  () => props.batch?.id,
  () => {
    filling = true
    edited.value = false
    savedNote.value = false
    saveError.value = null
    volumesText.value = volumesFromBatch()
    tempText.value = String(kegTemp.value.tempC)
    nextTick(() => (filling = false))
  }
)

const asNumber = (text: unknown): number | null => {
  const trimmed = String(text ?? '').trim().replace(',', '.')
  if (trimmed === '') return null
  const n = Number(trimmed)
  return Number.isFinite(n) ? n : null
}
const volumes = computed(() => asNumber(volumesText.value))
const tempC = computed(() => asNumber(tempText.value))

const { psi, loading, error } = useCarbonationPressure(volumes, tempC)

/** A cylinder's gauge is read roughly: whole bar, and psi to the nearest ten. */
const cylinderText = (from: number, upTo?: number) => {
  const span = (shown: (bar: number) => number) => [from, upTo].filter((bar) => bar !== undefined).map(shown).join('–')
  const bar = `${span((value) => value)} bar`
  const psi = `${span((value) => Math.round(value * PSI_PER_BAR / 10) * 10)} psi`
  return pressureFirst.value === 'bar' ? `${bar} (${psi})` : `${psi} (${bar})`
}

const sentence = computed(() => {
  if (tempC.value === null || psi.value === null) return null
  return guideSentence(
    formatPressure(psi.value, pressureFirst.value),
    psi.value,
    temperatureText(tempC.value),
    noun.value
  )
})

const volumesHint = computed(() => {
  const { source, range, family } = target.value
  const span = `${formatVolumes(range.min)}–${formatVolumes(range.max)}`
  // The usual levels are beer's: another drink is not told where "most
  // beers" sit, nor given a range nobody measured for it.
  if (!isWortBased(props.batch?.beverage_type)) {
    return source === 'batch'
      ? tx('Saved on this batch.')
      : tx('No usual level to go by for a {0}: still, lightly sparkling and sparkling are all made. Set the one you want.', [noun.value])
  }
  if (source === 'batch') {
    return family
      ? tx('Saved on this batch. Usual for {0}: {1}.', [family.label, span])
      : tx('Saved on this batch. Most beers sit at {0}.', [span])
  }
  if (source === 'style') return tx('Usual for {0}: {1}.', [family!.label, span])
  return tx('No style family to go by; most beers sit at {0}.', [span])
})

const tempHint = computed(() => {
  const shown = temperatureText(kegTemp.value.tempC)
  switch (kegTemp.value.source) {
    case 'conditioning':
      return tx('Saved on this batch: {0}. This is its conditioning temperature.', [shown])
    case 'carb':
      return tx('From the packaging record: {0}.', [shown])
    default:
      return tx('A typical keg fridge or freezer setting. Use what your controller holds.')
  }
})

// --- saving --------------------------------------------------------------

askBeforeLeaving(
  () => edited.value && (volumesText.value !== volumesFromBatch() || tempText.value !== String(kegTemp.value.tempC))
)

const saving = ref(false)
const saveError = ref<string | null>(null)
const savedNote = ref(false)

/** Something to save: both boxes valid, and not what the batch already has. */
const canSave = computed(() => {
  if (saving.value || volumes.value === null || tempC.value === null) return false
  return (
    volumes.value !== Number(props.batch?.target_co2_volumes ?? NaN) ||
    tempC.value !== Number(props.batch?.conditioning_temp_c ?? NaN) ||
    tempC.value !== Number(props.batch?.carb_temp_c ?? NaN)
  )
})

async function save() {
  if (!canSave.value) return
  saving.value = true
  // A suggestion that is saved counts as typed: the answer must not replace it.
  edited.value = true
  saveError.value = null
  const { data, error: refused, elsewhere } = await updateCarbonationPlan(
    String(props.batch.id),
    {
      target_co2_volumes: volumes.value,
      conditioning_temp_c: tempC.value,
      carb_temp_c: tempC.value,
    },
    loaded
  )
  saving.value = false
  if (refused.value) {
    saveError.value = refused.value
    return
  }
  if (data.value) loaded = data.value
  if (elsewhere.length) {
    const figures = {
      target_co2_volumes: `${tx('Target carbonation (volumes of CO2)')} ${loaded.target_co2_volumes ?? tx('empty')}`,
      temperature: `${tx('Temperature')} ${temperatureText(suggestedKegTemp(loaded).tempC)}`,
    }
    saveError.value = changedElsewhereText([
      ...new Set(elsewhere.map((key) => (key === 'target_co2_volumes' ? figures[key] : figures.temperature))),
    ])
    return
  }
  edited.value = false
  savedNote.value = true
}

onMounted(() => {
  loadCurrentUser()
})
</script>
