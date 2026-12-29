<script setup lang="ts">
/**
 * What was spent each year, as columns of equipment, ingredients and the rest
 * (#202). A year is a button: it chooses what the lists under it show. Every
 * column says its amount, and the lists have the parts in numbers.
 */
import { computed, onMounted, ref } from 'vue'
import { shownMoney } from '@/lib/numbers'
import type { YearColumn } from '@/lib/spendingTrends'
import { tx } from '@/lib/translate'

const props = defineProps<{ columns: YearColumn[] }>()
const chosen = defineModel<number | null>({ required: true })

/** Pixels from the highest amount down to the lowest. */
const HEIGHT = 180

const PARTS = [
  { key: 'rest', label: () => tx('Everything else'), colour: 'bg-[hsl(var(--yeast))]' },
  { key: 'ingredients', label: () => tx('Ingredients'), colour: 'bg-[hsl(var(--malt))]' },
  { key: 'equipment', label: () => tx('Equipment'), colour: 'bg-[hsl(var(--water))]' },
] as const

const sum = (column: YearColumn, sign: 1 | -1) =>
  PARTS.reduce((total, part) => total + Math.max(0, sign * column[part.key]), 0)
const above = computed(() => Math.max(0, ...props.columns.map((column) => sum(column, 1))))
const below = computed(() => Math.max(0, ...props.columns.map((column) => sum(column, -1))))
const pixels = (amount: number) => (amount / (above.value + below.value || 1)) * HEIGHT

/** The parts that stand on the line, or hang under it: more came back than was spent. */
const bars = (column: YearColumn, sign: 1 | -1) =>
  PARTS.map((part) => ({ ...part, amount: sign * column[part.key] })).filter((part) => part.amount > 0)

const money = (amount: number) => shownMoney(amount)
const inWords = (column: YearColumn) =>
  column.orders
    ? tx('{0}: {1}. Equipment {2}, ingredients {3}, everything else {4}.', [
        column.year, money(column.total), money(column.equipment), money(column.ingredients), money(column.rest),
      ])
    : tx('{0}: no orders', [column.year])

const press = (year: number) => { chosen.value = chosen.value === year ? null : year }

// On a phone with many years the newest are in view, the rest to the left.
const scroller = ref<HTMLElement | null>(null)
onMounted(() => { if (scroller.value) scroller.value.scrollLeft = scroller.value.scrollWidth })
</script>

<template>
  <div>
    <ul class="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      <li v-for="part in [...PARTS].reverse()" :key="part.key" class="flex items-center gap-1.5">
        <span class="h-3 w-3 rounded-sm" :class="part.colour" aria-hidden="true"></span>{{ part.label() }}
      </li>
    </ul>
    <div ref="scroller" class="mt-3 overflow-x-auto">
      <div
        class="grid gap-1 sm:gap-2" role="group" aria-label="Years"
        :style="{ gridTemplateColumns: `repeat(${columns.length}, minmax(3rem, 1fr))` }">
        <button
          v-for="column in columns" :key="column.year" type="button"
          class="flex flex-col items-center rounded-lg border border-transparent px-0.5 py-2 text-xs sm:text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
          :class="[
            column.orders ? 'hover:border-primary/60 hover:bg-muted/50' : 'cursor-default text-muted-foreground',
            chosen === column.year ? 'border-primary bg-muted' : '',
          ]"
          :disabled="!column.orders" :aria-pressed="chosen === column.year" :aria-label="inWords(column)"
          :title="inWords(column)" :data-test="`year-${column.year}`" @click="press(column.year)">
          <span class="flex w-full flex-col items-center justify-end" :style="{ height: `${pixels(above) + 28}px` }">
            <span class="mb-1 whitespace-nowrap font-semibold tabular-nums">{{ shownMoney(column.total, 'EUR', true) }}</span>
            <span class="flex w-4/5 max-w-16 flex-col gap-0.5">
              <span
                v-for="bar in bars(column, 1)" :key="bar.key" class="block min-h-0.5 first:rounded-t"
                :class="bar.colour" :data-test="`bar-${bar.key}`" :style="{ height: `${pixels(bar.amount)}px` }"></span>
            </span>
          </span>
          <span class="block h-px w-full bg-border" aria-hidden="true"></span>
          <span v-if="below" class="flex w-4/5 max-w-16 flex-col gap-0.5" :style="{ height: `${pixels(below)}px` }">
            <span
              v-for="bar in bars(column, -1)" :key="bar.key" class="block min-h-0.5 last:rounded-b"
              :class="bar.colour" :data-test="`under-${bar.key}`" :style="{ height: `${pixels(bar.amount)}px` }"></span>
          </span>
          <span class="mt-1.5">{{ column.year }}</span>
        </button>
      </div>
    </div>
  </div>
</template>
