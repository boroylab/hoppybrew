<script setup lang="ts">
/**
 * Under an ingredient of the planning cards: stock that may be it under
 * another name, for the brewer to say so, and what was said, to take back
 * (#250). Nothing is counted or taken from a suggestion before that. And what
 * is on the shopping list for another batch, or on the shelf and needed by
 * another one too (#381).
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import { formatStockQuantity } from '@/composables/inventoryManage'
import type { OrderShare, StockHints } from '@/composables/batchIngredientRows/types'

const props = defineProps<{
  row: StockHints & OrderShare & { name: string; taken?: boolean }
  /** A viewer sees it, and cannot say which it is. */
  readOnly?: boolean
}>()
/** The stock item the ingredient is; null for "not this one". */
defineEmits<{ choose: [stockItemId: number | null] }>()

const maybe = computed(() => (props.row.taken ? [] : props.row.suggestions ?? []))
</script>

<template>
  <template v-if="!row.taken">
    <p
      v-for="other in row.neededBy" :key="`stock ${other.name}`"
      class="break-words text-xs font-normal text-warn" data-testid="stock-needed-by"
    >
      {{ other.name }} needs {{ other.amount }} of this stock too. There is not enough for all.
    </p>
    <p
      v-for="other in row.forOthers" :key="`order ${other.name}`"
      class="break-words text-xs font-normal text-muted-foreground" data-testid="ordered-for"
    >
      On the shopping list for {{ other.name }}: {{ other.amount }}. Not counted here.
    </p>
  </template>
  <div v-if="row.chosenStock" class="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground" data-testid="stock-chosen">
    <span class="min-w-0 break-words">From your stock: {{ row.chosenStock }}</span>
    <Button
      v-if="!readOnly && !row.taken" variant="link" size="sm" class="h-auto min-h-8 p-0 text-xs"
      :aria-label="`Not this one: ${row.chosenStock}`" @click="$emit('choose', null)"
    >
      Not this one
    </Button>
  </div>
  <ul v-if="maybe.length" class="mt-1 space-y-1 text-xs" data-testid="stock-suggestions">
    <li v-for="item in maybe" :key="item.id" class="flex flex-wrap items-center gap-x-2">
      <span class="min-w-0 break-words text-muted-foreground">
        Maybe the same: {{ item.name }}, {{ formatStockQuantity(item.on_hand, item.unit) }}
      </span>
      <Button
        v-if="!readOnly" variant="outline" size="sm" class="h-8 px-2 text-xs"
        :aria-label="`Use ${item.name} for ${row.name}`" @click="$emit('choose', item.id)"
      >
        Use this stock
      </Button>
    </li>
  </ul>
</template>
