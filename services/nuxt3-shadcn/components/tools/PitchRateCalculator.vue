<script setup lang="ts">
/**
 * The Yeast tab's card on the Tools page: how much yeast to pitch.
 *
 * Extracted from pages/tools.vue (#66). Presentational: the boxes are
 * `v-model`s and the page's usePitchRateCalculator does the asking.
 */
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '~/components/ui/card'
import { Input } from '~/components/ui/input'
import { Label } from '~/components/ui/label'
import CalculatorStatus from '~/components/tools/CalculatorStatus.vue'
import YeastAmount from '~/components/YeastAmount.vue'
import type { InputGap } from '@/composables/useCalculators'
import type { PitchAnswer } from '@/composables/useYeastPitch'
import { PITCH_RATE_CHOICES, YEAST_PACK_CHOICES, type YeastPack } from '@/lib/yeastPitch'

defineProps<{
  answer: PitchAnswer | null
  loading: boolean
  missing: InputGap | null
  error: string | null
}>()

const targetGravity = defineModel<number>('targetGravity')
const batchVolumeYeast = defineModel<number>('batchVolumeYeast')
const pitchRate = defineModel<number>('pitchRate')
const yeastPack = defineModel<YeastPack>('yeastPack')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Yeast Pitch Rate Calculator</CardTitle>
      <CardDescription
        >Calculate required yeast cells for healthy
        fermentation</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="targetGravity">Target Gravity</Label>
          <Input
            id="targetGravity"
            v-model.number="targetGravity"
            type="number"
            gravity
            step="0.001"
          />
        </div>
        <div class="space-y-2">
          <Label for="batchVolumeYeast">Batch Volume (L)</Label>
          <Input
            id="batchVolumeYeast"
            v-model.number="batchVolumeYeast"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="pitchRate">Pitch Rate (million cells/mL/°P)</Label>
          <select
            id="pitchRate"
            v-model="pitchRate"
            class="flex h-10 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
          >
            <option v-for="choice in PITCH_RATE_CHOICES" :key="choice.value" :value="choice.value">{{ choice.label }}</option>
          </select>
        </div>
        <div class="space-y-2">
          <Label for="yeastPack">Yeast Type</Label>
          <select
            id="yeastPack"
            v-model="yeastPack"
            class="flex h-10 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
          >
            <option v-for="choice in YEAST_PACK_CHOICES" :key="choice.value" :value="choice.value">{{ choice.label }}</option>
          </select>
        </div>
      </div>
      <div class="mx-auto max-w-md space-y-3 border-t pt-4">
        <YeastAmount name="yeast" :answer="answer" :dry="yeastPack === 'dry'" :loading="loading" />
        <CalculatorStatus name="yeast" :missing="missing" :error="error" :stale="!!answer" />
      </div>
    </CardContent>
  </Card>
</template>
