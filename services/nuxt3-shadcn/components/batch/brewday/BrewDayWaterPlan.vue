<script setup lang="ts">
/**
 * The litres of mash and sparge water (#280), on the two cards where they are
 * measured out: Initialization and Mashing.
 */
import { decimalMark } from '@/lib/numbers'
import type { BrewDayWater } from '@/composables/brewDayWater'

defineProps<{ water: BrewDayWater }>()

const litres = (value: number | null) => (value === null ? '—' : `${decimalMark(value)} L`)
</script>

<template>
  <div class="mt-3 rounded-md bg-water/10 px-3 py-2 text-sm" data-testid="brew-day-water">
    <p class="flex flex-wrap items-center gap-x-4 gap-y-1">
      <Icon name="mdi:water" class="h-4 w-4 text-water" />
      <template v-if="water.mashWater > 0">
        <span>Mash water: <strong>{{ litres(water.mashWater) }}</strong></span>
        <span>Sparge water: <strong>{{ litres(water.spargeWater) }}</strong></span>
      </template>
      <span v-else>Water: <strong>{{ litres(water.totalWater) }}</strong></span>
    </p>
    <p class="mt-1 text-xs text-muted-foreground">
      <template v-if="water.sizeMissing">This batch has no size, so not all of its water can be worked out. </template>
      <template v-if="water.typed">With the litres you typed in planning.</template>
      <template v-else>As worked out in planning.</template>
    </p>
    <p v-if="water.boilAssumed" class="mt-1 text-xs text-warn">The recipe has no boil time, so 60 min is counted.</p>
    <p v-if="water.mashTunLossL" class="mt-1 text-xs text-muted-foreground">
      {{ decimalMark(water.mashTunLossL) }} L of it stays behind in the mash tun.
    </p>
    <p v-if="water.typedForL" class="mt-1 text-xs text-warn">
      You typed the litres for {{ decimalMark(water.typedForL) }} L, and the batch has another size now. Check them in planning.
    </p>
  </div>
</template>
