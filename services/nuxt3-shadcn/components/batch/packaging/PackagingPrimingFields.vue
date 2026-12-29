<script setup lang="ts">
/**
 * The priming branch of the packaging sheet: sugar, the beer's warmest
 * temperature and the amount. Extracted from BatchPackagingSheet.vue (#66).
 * Shown only while "Priming sugar" is chosen; the values live in the sheet,
 * so switching to another branch and back keeps them.
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  packagingNumber,
  packagingPrimingRequest,
  type PackagingForm,
  type PackagingRaw,
} from '@/composables/packagingSheet'
import PressureInput from '@/components/PressureInput.vue'
import CalculatorStatus from '@/components/tools/CalculatorStatus.vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { useTemperatureText } from '@/composables/useTemperatureText'
import { shownSugarGrams, type PrimingSugarResponse } from '@/composables/usePrimingSugarCalculator'
import { formatVolumes } from '@/lib/carbonationGuide'
import { tx } from '@/lib/translate'

const props = defineProps<{
  form: PackagingForm
  raw: PackagingRaw
  /** Sugar would not do what it does in a beer (`finishing.priming_warning`). */
  noSuggestion?: boolean
  /** psi in the fermenter by the readings or the plan, when they say. */
  fermentationPressure?: number | null
}>()

/*
 * "For 2.4 volumes in 19 L, warmest 20 °C: 111 g -- Use 111 g": from the same
 * calculator as the Tools page. Only ever offered: the box records what went
 * in, so what the brewer typed stays until he presses the button.
 */
const request = computed(() => packagingPrimingRequest(props.form, props.raw))
const { result, loading, error } = useCalculatorRequest<PrimingSugarResponse>(
  '/api/calculators/priming-sugar',
  () => (props.noSuggestion ? null : request.value.body)
)
const temperatureText = useTemperatureText()
const grams = computed(() => {
  const g = error.value ? null : result.value?.grams
  if (typeof g !== 'number' || g <= 0) return null
  return shownSugarGrams(g)
})
const suggestion = computed(() => {
  if (props.noSuggestion) return null
  const { missing } = request.value
  if (missing.length) {
    return tx('For a suggestion, fill in: {0}.', [missing.join(', ')])
  }
  if (error.value || !result.value) return null
  const target = formatVolumes(Number(props.raw.target_co2_volumes))
  return grams.value == null
    ? tx('No sugar needed for {0} volumes: after {1} it still holds {2}.', [
        target,
        temperatureText(Number(packagingNumber(props.raw.priming_temp_c))),
        formatVolumes(result.value.residual_co2_volumes),
      ])
    : tx('Suggested for {0} volumes in {1} L that was {2} at its warmest: {3} g', [
        target,
        props.raw.packaged_volume_l,
        temperatureText(Number(packagingNumber(props.raw.priming_temp_c))),
        grams.value,
      ])
})
/** The box holds what the readings or the plan say, not what was typed. */
const pressureFromBatch = computed(
  () => props.fermentationPressure != null && props.raw.priming_pressure_psi === props.fermentationPressure
)
/** Already what the box holds: no button to press. */
const inUse = computed(() => packagingNumber(props.raw.priming_sugar_g) === grams.value)

function applySuggestion() {
  // The sheet's own state, edited in place as the boxes above edit it.
  if (grams.value != null) props.raw.priming_sugar_g = grams.value
}
</script>

<template>
  <div class="space-y-4" data-testid="packaging-priming-branch">
    <div class="space-y-2">
      <Label for="pkg-sugar-type">Priming sugar</Label>
      <select
        id="pkg-sugar-type"
        v-model="form.priming_sugar_type"
        class="flex h-11 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
      >
        <option value="table">Table sugar (sucrose)</option>
        <option value="corn">Corn sugar (dextrose)</option>
        <option value="dme">Dry malt extract</option>
        <option value="honey">Honey</option>
      </select>
    </div>
    <div class="space-y-2">
      <Label for="pkg-priming-temp">Warmest temperature since fermentation ended (°C)</Label>
      <Input
        id="pkg-priming-temp"
        v-model="raw.priming_temp_c"
        type="number"
        inputmode="decimal"
        step="0.5"
        class="h-11"
        placeholder="e.g. 20"
      />
      <p class="text-xs text-muted-foreground">
        Not what it reads after a cold crash: CO2 that left
        while it was warm does not come back when you chill it.
      </p>
    </div>
    <div class="space-y-2">
      <Label for="pkg-priming-pressure">Pressure in the fermenter at that time</Label>
      <PressureInput
        id="pkg-priming-pressure"
        :model-value="raw.priming_pressure_psi"
        stored-unit="psi"
        class="h-11"
        :placeholder="0"
        @update:model-value="(v) => (raw.priming_pressure_psi = v ?? '')"
      />
      <p class="text-xs text-muted-foreground" data-testid="packaging-priming-pressure-hint">
        <template v-if="pressureFromBatch">{{ tx('From the readings or the fermentation plan of this batch. Change it if it is not right.') }}</template>
        {{ tx('Beer that fermented under pressure already holds more CO2 and needs less sugar. With an airlock it is 0.') }}
      </p>
    </div>
    <div class="space-y-2">
      <Label for="pkg-sugar-g">Priming sugar (g)</Label>
      <Input
        id="pkg-sugar-g"
        v-model="raw.priming_sugar_g"
        type="number"
        inputmode="decimal"
        step="1"
        class="h-11"
        placeholder="e.g. 111"
      />
      <CalculatorStatus
        v-if="!noSuggestion"
        name="packaging-priming"
        :missing="request.impossible"
      />
      <p
        v-if="suggestion"
        class="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground"
        :class="loading ? 'opacity-50' : ''"
        data-testid="packaging-suggested-sugar"
      >
        <span>{{ suggestion }}</span>
        <Button
          v-if="grams != null && !inUse"
          type="button"
          size="sm"
          variant="outline"
          class="h-7 px-2"
          :disabled="loading"
          data-testid="packaging-use-suggested-sugar"
          @click="applySuggestion"
        >
          {{ tx('Use {0} g', [grams]) }}
        </Button>
      </p>
    </div>
  </div>
</template>
