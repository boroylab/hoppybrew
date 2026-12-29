<script setup lang="ts">
/**
 * Mash pH on the Mashing card: predicted (from the defined water and the
 * grain bill) → measured → corrected → learned, plus the corrective-measures
 * notes. Extracted from BrewDayWorkflow.vue (#66); the prediction and the
 * typed text live in `useBrewDayMashPh`, so collapsing the card loses nothing.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { MASH_PH_MAX, MASH_PH_MIN } from '@/composables/brewDay'
import type { MashPhReadout } from '@/composables/brewDayMash'
import { decimalMark } from '@/lib/numbers'
import { fromServer } from '@/lib/translateServer'

defineProps<{
  predictedMashPh: number | null
  residualAlkalinity: number | null
  /** L of water per kg of malt the prediction is for. */
  thickness?: number | null
  /** What else the prediction leaned on, as the server says it. */
  notes?: string[]
  targetWaterName: string | null
  mashPhInput: string
  phReadout: MashPhReadout | null
  corrections: string
}>()
const emit = defineEmits<{
  'ph-input': [value: string]
  'update:corrections': [value: string]
}>()
</script>

<template>
  <div class="mt-4 border-t pt-3">
    <p class="mb-2 flex items-center gap-2 text-sm font-medium">
      <Icon name="mdi:ph" class="h-4 w-4 text-ph" />
      Mash pH
    </p>

    <!-- Predicted from the target water profile's residual alkalinity -->
    <div
      v-if="predictedMashPh != null"
      class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md bg-muted/40 px-3 py-2 text-sm"
    >
      <span>
        Predicted from water and grain bill:
        <strong class="text-ph" data-testid="predicted-mash-ph">{{ decimalMark(predictedMashPh) }}</strong>
      </span>
      <span class="text-xs text-muted-foreground">
        residual alkalinity {{ decimalMark(residualAlkalinity) }} mEq/L
        <template v-if="targetWaterName"> · {{ targetWaterName }}</template>
        <template v-if="thickness"> · {{ decimalMark(thickness) }} L of water per kg of malt</template>
      </span>
      <span class="text-xs text-muted-foreground">an estimate, ±0.15 at best — the gap to your reading is what we record</span>
      <span v-for="note in notes" :key="note" class="basis-full text-xs text-muted-foreground" data-testid="mash-ph-note">
        {{ fromServer(note) }}
      </span>
    </div>
    <p v-else class="mb-3 text-xs text-muted-foreground">
      Select a target water profile in planning to predict the mash pH.
    </p>

    <!-- Measured -->
    <div class="flex flex-wrap items-end gap-3">
      <div class="space-y-1">
        <Label class="text-xs text-muted-foreground">Measured mash pH</Label>
        <Input
          :model-value="mashPhInput"
          type="number"
          inputmode="decimal"
          step="0.01"
          placeholder="e.g. 5.4"
          class="h-9 w-28"
          @update:model-value="(v) => emit('ph-input', String(v))"
        />
      </div>
      <p class="pb-2 text-xs text-muted-foreground">Target {{ decimalMark(MASH_PH_MIN) }}–{{ decimalMark(MASH_PH_MAX) }}</p>
    </div>
    <p class="mt-1 text-xs text-muted-foreground">
      Cool the sample to room temperature first: a hot sample reads lower.
    </p>

    <!-- Correction + what we learned -->
    <div v-if="phReadout" class="mt-2 space-y-2">
      <p
        class="rounded-md px-3 py-2 text-sm"
        :class="phReadout.inRange
          ? 'bg-good/10 text-good'
          : 'bg-warn/10 text-warn'"
      >
        <template v-if="phReadout.inRange">
          {{ decimalMark(phReadout.measured) }} is within the {{ decimalMark(MASH_PH_MIN) }}–{{ decimalMark(MASH_PH_MAX) }} target.
        </template>
        <template v-else-if="phReadout.tone === 'check'">
          A mash cannot have a pH of {{ decimalMark(phReadout.measured) }}. Check this number.
        </template>
        <template v-else>
          {{ decimalMark(phReadout.measured) }} is {{ phReadout.tone === 'high' ? 'above' : 'below' }} target. {{ phReadout.dose }}
        </template>
      </p>
      <p v-if="phReadout.offset != null" class="text-xs text-muted-foreground">
        <Icon name="mdi:school-outline" class="mr-1 inline h-3.5 w-3.5" />
        Measured {{ phReadout.offset > 0 ? '+' : '' }}{{ decimalMark(phReadout.offset) }} vs the water prediction —
        noted so the next batch on this water can start from experience.
      </p>
    </div>

    <div class="mt-3 space-y-1">
      <Label class="text-xs text-muted-foreground">Corrective measures</Label>
      <Textarea
        :model-value="corrections"
        placeholder="Record any salt/acid additions or adjustments you made…"
        class="min-h-[60px]"
        @update:model-value="(v: string) => emit('update:corrections', v)"
      />
    </div>
  </div>
</template>
