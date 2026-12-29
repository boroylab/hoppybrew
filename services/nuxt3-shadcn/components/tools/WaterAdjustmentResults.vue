<script setup lang="ts">
/**
 * The results block of the Water Adjust tab: salt additions, the final water,
 * the key ratios and the mash pH estimate -- or, while a box is empty, the
 * line naming it.
 *
 * Extracted from pages/tools.vue (#66). Presentational: everything shown
 * comes from the page's useWaterAdjustment.
 */
import { computed } from 'vue'
import CalculatorStatus from '~/components/tools/CalculatorStatus.vue'
import {
  BREWING_SALTS as salts,
  ION_LABELS,
  type WaterAdjustmentResult,
  type WaterIonProfile,
  type WaterMiss,
} from '@/composables/waterSalts'
import type { InputGap } from '@/composables/useCalculators'
import { mashPhInRange, type MashPhResponse } from '@/composables/useWaterAdjustment'
import { decimalMark } from '@/lib/numbers'
import { tx } from '@/lib/translate'
import { fromServer } from '@/lib/translateServer'
import { sulfateBalance, totalHardness } from '@/lib/waterCharacter'

const props = defineProps<{
  /** The first empty or impossible box; the results are held back while set. */
  waterMissing: InputGap | null
  waterAdjustments: WaterAdjustmentResult
  /** What of the final water is not what was asked for. */
  targetMisses: WaterMiss[]
  waterVolume: number
  /** The estimate as printed: a number, or a dash. */
  mashPhFigure: string
  mashPhResult: MashPhResponse | null
  mashPhLoading: boolean
  mashPhError: string | null
  mashPhVerdict: string
}>()

const IONS: { ion: keyof WaterIonProfile; symbol: string }[] = [
  { ion: 'calcium', symbol: 'Ca²⁺' },
  { ion: 'magnesium', symbol: 'Mg²⁺' },
  { ion: 'sodium', symbol: 'Na⁺' },
  { ion: 'chloride', symbol: 'Cl⁻' },
  { ion: 'sulfate', symbol: 'SO₄²⁻' },
  { ion: 'bicarbonate', symbol: 'HCO₃⁻' },
]
/** Those worth a word; a figure that is close only shows its target. */
const farMisses = computed(() => props.targetMisses.filter((miss) => !miss.close))
const isFar = (ion: keyof WaterIonProfile) => farMisses.value.some((miss) => miss.ion === ion)
/** Sulfate to chloride; a dash for a water with neither. */
const ratio = computed(() => {
  const { sulfate, chloride } = props.waterAdjustments.finalWater
  if (chloride > 0) return (sulfate / chloride).toFixed(2)
  return sulfate > 0 ? '∞' : '-'
})
const balance = computed(() => {
  const said = sulfateBalance(props.waterAdjustments.finalWater)
  return said && { crisp: tx('Hoppy/Bitter'), balanced: tx('Balanced'), round: tx('Malty/Sweet'), little: tx('Too little sulfate and chloride to taste.') }[said]
})
const mashPhOutside = computed(() => props.mashPhResult !== null && !mashPhInRange(props.mashPhResult))
const missOf = (ion: keyof WaterIonProfile) => props.targetMisses.find((miss) => miss.ion === ion)
</script>

<template>
  <CalculatorStatus v-if="waterMissing" name="water" class="pt-4 border-t" :missing="waterMissing" />
  <div v-else class="pt-4 border-t space-y-4" data-testid="water-results">
    <h3 class="text-lg font-semibold">Salt Additions Required</h3>
    <p v-if="farMisses.length" class="text-sm text-muted-foreground">
      These salts do not reach every target. What misses is marked below.
    </p>

    <!-- Salt Additions Table -->
    <div class="bg-muted p-4 rounded-lg">
      <div
        class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
      >
        <div
          v-for="(amount, salt) in waterAdjustments.salts"
          :key="salt"
          class="rounded border bg-card p-3"
        >
          <div class="font-semibold text-sm">
            {{ salts[salt as keyof typeof salts].name }}
          </div>
          <div class="text-2xl font-bold text-primary">
            {{ decimalMark(amount.toFixed(2)) }} g
          </div>
          <div class="text-sm text-muted-foreground">
            {{ decimalMark(((amount * 1000) / waterVolume).toFixed(1)) }} mg/L
          </div>
          <p v-if="String(salt) === 'calcium_chloride' && amount > 0" class="mt-1 text-xs text-muted-foreground">
            Grams of the dry salt. Liquid calcium chloride from the shop is weaker: do not weigh it out by this figure.
          </p>
        </div>
      </div>
    </div>

    <!-- Final Water Profile -->
    <div class="space-y-3">
      <h4 class="font-semibold">Calculated Final Water Profile</h4>
      <div
        class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4 text-sm"
      >
        <div
          v-for="{ ion, symbol } in IONS"
          :key="ion"
          class="text-center p-2 rounded"
          :class="isFar(ion) ? 'bg-warn/10' : 'bg-muted'"
          :data-testid="`final-${ion}`"
        >
          <div class="font-medium">{{ symbol }}</div>
          <div class="text-xl font-bold" :class="{ 'text-warn': isFar(ion) }">
            {{ waterAdjustments.finalWater[ion].toFixed(0) }}
          </div>
          <div class="text-xs text-muted-foreground">ppm</div>
          <div v-if="missOf(ion)" class="text-xs" :class="isFar(ion) ? 'text-warn' : 'text-muted-foreground'">target {{ missOf(ion)!.target }}</div>
        </div>
      </div>

      <!-- What misses its target, and what would help (#264) -->
      <div v-if="farMisses.length" class="rounded-lg bg-warn/10 p-3 text-sm" data-testid="water-misses">
        <p class="font-medium text-warn">
          <Icon name="mdi:alert-outline" class="mr-1 inline h-4 w-4" />
          Not every target is reached
        </p>
        <ul class="mt-2 space-y-2">
          <li v-for="miss in farMisses" :key="miss.ion">
            <strong>{{ ION_LABELS[miss.ion] }}: {{ miss.reached }} ppm, target {{ miss.target }}.</strong>
            {{ miss.help }}
          </li>
        </ul>
      </div>

      <!-- Key Ratios & pH -->
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mt-4">
        <div
          class="text-center p-3 bg-water/10 rounded-lg"
          data-testid="water-ratio"
        >
          <div class="font-medium text-sm">SO₄:Cl Ratio</div>
          <div class="text-2xl font-bold text-water">
            {{ decimalMark(ratio) }}
          </div>
          <div class="text-xs text-water">{{ balance }}</div>
        </div>
        <div
          class="text-center p-3 rounded-lg"
          :class="mashPhOutside ? 'bg-warn/10' : 'bg-ph/10'"
        >
          <div class="font-medium text-sm">Estimated Mash pH</div>
          <div
            class="text-2xl font-bold transition-opacity"
            :class="[mashPhOutside ? 'text-warn' : 'text-ph', { 'opacity-50': mashPhLoading }]"
            data-testid="mash-ph"
          >
            {{ decimalMark(mashPhFigure)
            }}<span
              v-if="mashPhResult"
              class="text-sm font-normal"
            >
              ± {{ decimalMark(mashPhResult.uncertainty_ph.toFixed(2)) }}</span
            >
          </div>
          <div class="text-xs" :class="mashPhOutside ? 'text-warn' : 'text-ph'" data-testid="mash-ph-verdict">
            {{ mashPhVerdict }}
          </div>
        </div>
        <div
          class="text-center p-3 bg-neutral/10 rounded-lg"
        >
          <div class="font-medium text-sm">Total Hardness</div>
          <div class="text-2xl font-bold text-neutral">
            {{ totalHardness(waterAdjustments.finalWater.calcium, waterAdjustments.finalWater.magnesium).toFixed(0) }}
          </div>
          <div class="text-xs text-neutral">ppm CaCO₃</div>
        </div>
      </div>

      <!-- Where the pH figure comes from, and how far to trust it. -->
      <div
        v-if="mashPhResult"
        class="text-xs text-muted-foreground space-y-1"
        data-testid="mash-ph-detail"
      >
        <p>
          Mash pH at room temperature, estimated from the grain bill
          ({{ decimalMark(mashPhResult.grist_ph.toFixed(2)) }} in distilled water)
          and the water's residual alkalinity ({{
            decimalMark(mashPhResult.residual_alkalinity_meq_l.toFixed(2))
          }}
          mEq/L) at
          {{ decimalMark(mashPhResult.mash_thickness_l_per_kg.toFixed(1)) }} L/kg.
          It is an estimate: malts of the same type vary between
          maltsters, so measure the mash and trust the meter.
        </p>
        <p v-for="note in mashPhResult.notes" :key="note">
          {{ fromServer(note) }}
        </p>
      </div>
      <CalculatorStatus
        name="mash-ph"
        :error="mashPhError"
        :stale="!!mashPhResult"
      />
    </div>
  </div>
</template>
