<script setup lang="ts">
/**
 * How much yeast to pitch: grams and sachets of dry yeast, or packs of liquid
 * yeast and the starter one pack would need instead (#261).
 */
import { computed } from 'vue'
import { formatResult } from '@/composables/useCalculators'
import type { PitchAnswer } from '@/composables/useYeastPitch'
import { tx } from '@/lib/translate'
import { DRY_SACHET_G } from '@/lib/yeastPitch'

const props = defineProps<{
  /** Prefix of the data-testids. */
  name: string
  answer: PitchAnswer | null
  dry: boolean
  loading?: boolean
  /** Also the degrees Plato the count comes from. */
  plato?: boolean
}>()

const cells = computed(() => (props.answer ? tx('{0} billion', [formatResult(props.answer.cells_needed_billions, 0)]) : '-'))
const grams = computed(() => formatResult(props.answer?.dry_yeast_g, 1))
const packs = computed(() => formatResult(props.answer?.packages, 0))
const starter = computed(() => (props.answer?.starter_size_ml ? formatResult(props.answer.starter_size_ml / 1000, 1) : null))
const sachet = computed(() => props.answer?.package_g ?? DRY_SACHET_G)
</script>

<template>
  <dl class="space-y-2 text-sm transition-opacity" :class="{ 'opacity-50': loading }">
    <div v-if="plato" class="flex justify-between gap-4">
      <dt class="text-muted-foreground">Estimated °P</dt>
      <dd class="font-medium" :data-testid="`${name}-plato`">{{ formatResult(answer?.gravity_plato, 1) }}</dd>
    </div>
    <div class="flex justify-between gap-4">
      <dt class="text-muted-foreground">Cells Needed</dt>
      <dd class="font-medium" :data-testid="`${name}-cells`">{{ cells }}</dd>
    </div>
    <template v-if="dry">
      <div class="flex justify-between gap-4">
        <dt class="text-muted-foreground">Dry yeast needed</dt>
        <dd class="font-semibold text-yeast" :data-testid="`${name}-grams`">{{ grams }}<template v-if="answer"> g</template></dd>
      </div>
      <div class="flex justify-between gap-4">
        <dt class="text-muted-foreground">Sachets of {{ sachet }} g</dt>
        <dd class="font-semibold text-yeast" :data-testid="`${name}-packs`">{{ packs }}</dd>
      </div>
    </template>
    <template v-else>
      <div class="flex justify-between gap-4">
        <dt class="text-muted-foreground">Packs without a starter</dt>
        <dd class="font-semibold text-yeast" :data-testid="`${name}-packs`">{{ packs }}</dd>
      </div>
      <div v-if="starter" class="flex justify-between gap-4">
        <dt class="text-muted-foreground">Or 1 pack and a starter of</dt>
        <dd class="font-semibold text-yeast" :data-testid="`${name}-starter`">{{ starter }} L</dd>
      </div>
    </template>
  </dl>
</template>
