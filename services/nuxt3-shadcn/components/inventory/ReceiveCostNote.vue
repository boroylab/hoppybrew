<script setup lang="ts">
/** Under the unit cost, wherever an order line is received (`receiveCostNote`). */
import { computed } from 'vue'
import type { ReceiveOrderInput, WantedItem } from '~/composables/useInventoryLedger'
import { receiveCostNote } from '@/composables/receiveCost'

const props = defineProps<{ item: WantedItem | null | undefined; form: ReceiveOrderInput }>()
const note = computed(() => receiveCostNote(props.item, props.form))
</script>

<template>
    <p v-if="note" class="mt-1 text-xs text-muted-foreground" data-testid="receive-cost-note">{{ note }}</p>
</template>
