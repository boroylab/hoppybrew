<script setup lang="ts">
/**
 * What the same thing cost each time it was bought (#202). A line per thing,
 * all on one scale; pressing the row lists its orders with date and price.
 */
import { computed, ref } from 'vue'
import { orderPath } from '@/composables/orderList'
import { formatMoney } from '@/composables/orderTotals'
import type { BoughtAgain, SpendingBasis } from '@/composables/useSpending'
import { formatDate } from '@/lib/dates'
import { shownNumber } from '@/lib/numbers'
import { plural } from '@/lib/plural'
import { priceRows, type PriceDot, type PriceRow } from '@/lib/spendingTrends'
import { tx } from '@/lib/translate'

const props = defineProps<{ things: BoughtAgain[]; basis: SpendingBasis }>()

const FIRST = 8
const all = ref(false)
const open = ref<string | null>(null)
// One scale for the rows in view: a hidden one would flatten the others.
const shown = computed(() => priceRows(all.value ? props.things : props.things.slice(0, FIRST), props.basis))

// The line steps: a price holds until the order that changed it.
const left = (dot: PriceDot) => 3 + dot.x * 94
const top = (dot: PriceDot) => 85 - dot.y * 70
const path = (dots: PriceDot[]) =>
  dots.map((dot, i) => (i ? `H${left(dot)}V${top(dot)}` : `M${left(dot)},${top(dot)}`)).join('')

const year = (iso: string) => new Date(iso).getFullYear()
const years = ({ orders }: BoughtAgain) => {
  const [first, last] = [year(orders[0].ordered_at), year(orders[orders.length - 1].ordered_at)]
  return first === last ? String(first) : tx('{0} to {1}', [first, last])
}
const per = ({ per: { quantity, unit } }: BoughtAgain) => {
  if (unit === 'pcs') return ''
  return tx('per {0}', [quantity === 1 ? unit : `${shownNumber(quantity)} ${unit}`])
}
const change = ({ change: percent }: PriceRow) =>
  percent ? `${percent > 0 ? '+' : '−'}${Math.abs(percent)} %` : tx('Same price')
</script>

<template>
  <Card data-test="prices">
    <CardHeader class="pb-2">
      <CardTitle class="flex items-center gap-2 text-base">
        <Icon name="lucide:repeat" class="h-4 w-4" />Prices of what you buy again
      </CardTitle>
    </CardHeader>
    <CardContent>
      <p v-if="!things.length" class="text-sm text-muted-foreground">
        When the same thing is on two orders, you see here how its price changed.
      </p>
      <template v-else>
        <p class="mb-2 text-sm text-muted-foreground">Each dot is an order. Press a row to see them.</p>
        <div v-for="row in shown" :key="row.thing.key" class="border-t" :data-test="`price-${row.thing.key}`">
          <button
            type="button" :aria-expanded="open === row.thing.key"
            class="grid w-full grid-cols-[minmax(0,1fr)_auto_1.25rem] items-center gap-x-4 gap-y-1 rounded px-1 py-3 text-left hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring md:grid-cols-[minmax(0,1.4fr)_minmax(0,1.6fr)_11rem_6rem_1.25rem]"
            @click="open = open === row.thing.key ? null : row.thing.key">
            <span class="min-w-0">
              <span class="block break-words font-medium">{{ row.thing.name }}</span>
              <span class="block text-xs text-muted-foreground">{{ plural(row.dots.length, 'order') }}, {{ years(row.thing) }}</span>
            </span>
            <span class="relative col-span-3 row-start-2 h-11 border-b md:col-span-1 md:row-start-auto" aria-hidden="true">
              <svg class="absolute inset-0 h-full w-full text-primary" viewBox="0 0 100 100" preserveAspectRatio="none">
                <path :d="path(row.dots)" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke" />
              </svg>
              <span
                v-for="(dot, i) in row.dots" :key="i"
                class="absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-card bg-[hsl(var(--primary-text))]"
                :style="{ left: `${left(dot)}%`, top: `${top(dot)}%` }"></span>
            </span>
            <span class="col-span-3 row-start-3 text-sm tabular-nums md:col-span-1 md:row-start-auto md:text-right">
              {{ formatMoney(row.from) }} → {{ formatMoney(row.to) }}
              <span v-if="per(row.thing)" class="block text-xs text-muted-foreground">{{ per(row.thing) }}</span>
            </span>
            <span class="whitespace-nowrap text-right text-sm font-semibold tabular-nums" data-test="change">{{ change(row) }}</span>
            <Icon :name="open === row.thing.key ? 'lucide:chevron-up' : 'lucide:chevron-down'" class="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          </button>
          <div v-if="open === row.thing.key" class="px-1 pb-4 text-sm" data-test="orders">
            <ul class="max-w-xl">
              <li v-for="(order, i) in row.thing.orders" :key="i" class="flex flex-wrap justify-between gap-x-4 py-1">
                <span>
                  {{ formatDate(order.ordered_at) }}
                  <NuxtLink
                    v-if="order.order_reference" :to="orderPath(order.order_reference, order.supplier_id)"
                    class="ml-2 text-primary underline">Order {{ order.order_reference }}</NuxtLink>
                </span>
                <span class="tabular-nums">{{ formatMoney(order[basis]) }}</span>
              </li>
            </ul>
            <p class="mt-1 text-muted-foreground">
              {{ row.thing.supplier }}
              <NuxtLink v-if="row.thing.product_id" :to="`/products/${row.thing.product_id}`" class="ml-2 text-primary underline">Open the product</NuxtLink>
            </p>
          </div>
        </div>
        <Button v-if="things.length > FIRST" variant="outline" size="sm" class="mt-2" @click="all = !all">
          {{ all ? tx('Show less') : tx('Show all {0}', [things.length]) }}
        </Button>
      </template>
    </CardContent>
  </Card>
</template>
