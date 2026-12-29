<script setup lang="ts">
/** One split of the money, largest first, each with a bar: per category, supplier or country. */
import { computed } from 'vue'
import { formatMoney } from '@/composables/orderTotals'
import {
  barWidths,
  spendingAmount,
  type SpendingBasis,
  type SpendingEntry,
  type SupplierSpending,
} from '@/composables/useSpending'
import { plural } from '@/lib/plural'
import { fromServer } from '@/lib/translateServer'

const props = defineProps<{
  title: string
  icon: string
  entries: (SpendingEntry | SupplierSpending)[]
  basis: SpendingBasis
  /** The rows are suppliers: each links to its page and says its country and orders. */
  suppliers?: boolean
}>()

const rows = computed(() => {
  const widths = barWidths(props.entries, props.basis)
  const entries = props.entries as SupplierSpending[]
  return entries.map((entry, i) => ({ entry, width: widths[i], amount: formatMoney(spendingAmount(entry, props.basis)) }))
})
</script>

<template>
  <Card>
    <CardHeader class="pb-2">
      <CardTitle class="flex items-center gap-2 text-base">
        <Icon :name="icon" class="h-4 w-4" />{{ title }}
      </CardTitle>
    </CardHeader>
    <CardContent class="space-y-3">
      <div v-for="{ entry, width, amount } in rows" :key="entry.key" :data-test="`${suppliers ? 'supplier' : 'row'}-${entry.key}`">
        <div class="flex items-baseline justify-between gap-3 text-sm">
          <span v-if="suppliers" class="min-w-0 break-words">
            <NuxtLink
              v-if="entry.supplier_id" :to="`/suppliers/${entry.supplier_id}`"
              class="font-medium hover:text-primary hover:underline">{{ entry.label }}</NuxtLink>
            <span v-else class="font-medium">{{ fromServer(entry.label) }}</span>
            <Badge v-if="entry.country" variant="outline" class="ml-2 py-0 text-xs">{{ entry.country }}</Badge>
            <span class="ml-2 whitespace-nowrap text-xs text-muted-foreground">{{ plural(entry.orders, 'order') }}</span>
          </span>
          <span v-else class="min-w-0 break-words font-medium">{{ fromServer(entry.label) }}</span>
          <span class="whitespace-nowrap tabular-nums">{{ amount }}</span>
        </div>
        <div class="mt-1 h-2 overflow-hidden rounded bg-muted">
          <div class="h-full rounded bg-primary" :style="{ width: `${width}%` }"></div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
