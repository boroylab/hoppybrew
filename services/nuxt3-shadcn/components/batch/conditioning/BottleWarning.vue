<script setup lang="ts">
/**
 * What the bottles of this batch may do, for as long as they stand: on the
 * conditioning page and on a finished batch. For a beer that was bottled above
 * the final gravity expected, with the way to say that it was right.
 */
import { watch } from 'vue'
import { Icon } from '#components'
import HighFinalGravity from '@/components/batch/fermentation/HighFinalGravity.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useFermentationState } from '@/composables/useFermentationState'
import { fromServer } from '@/lib/translateServer'

const props = defineProps<{ batchId: number | string; warning: string }>()
const emit = defineEmits<{ changed: [] }>()

const { readOnly } = useCurrentUser()
const { state, fetchState } = useFermentationState(() => props.batchId)
watch(() => [props.batchId, props.warning], fetchState, { immediate: true })
</script>

<template>
  <div class="space-y-3 rounded-md border border-warn/40 bg-warn/10 p-3 text-sm text-foreground">
    <p class="flex items-start gap-2" role="alert" data-testid="bottle-pressure-warning">
      <Icon name="mdi:alert" class="mt-0.5 h-4 w-4 shrink-0" />
      <span>{{ fromServer(warning) }}</span>
    </p>
    <HighFinalGravity
      v-if="state?.warning && state.can_be_right"
      :batch-id="batchId"
      :state="state"
      bottled
      :read-only="readOnly"
      @changed="emit('changed')"
    />
  </div>
</template>
