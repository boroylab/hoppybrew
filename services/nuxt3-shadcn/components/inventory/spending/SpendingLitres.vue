<script setup lang="ts">
/**
 * What a litre has cost so far, year by year (#202): a line, with the price
 * over every dot and the litres of the year under it, so nothing hides behind
 * a hover.
 */
import { computed, onMounted, ref } from 'vue'
import { formatMoney } from '@/composables/orderTotals'
import type { SpendingBasis, SpendingSummary } from '@/composables/useSpending'
import { shownNumber } from '@/lib/numbers'
import { litreCosts, type LitreShare } from '@/lib/spendingTrends'
import { tx } from '@/lib/translate'

const props = defineProps<{ summary: SpendingSummary; basis: SpendingBasis; thisYear: number }>()

const share = ref<LitreShare>('everything')
const points = computed(() => litreCosts(props.summary, props.basis, share.value, props.thisYear))
const top = computed(() => Math.max(0, ...points.value.map((point) => point.cost ?? 0)) || 1)

/** Percent of the plot, 0 to the left and at the top. The top fifth is for the price of the highest dot. */
const dots = computed(() =>
  points.value.flatMap((point, i) =>
    point.cost === null
      ? []
      : [{
          ...point,
          cost: point.cost,
          x: ((i + 0.5) / points.value.length) * 100,
          y: 100 - (Math.max(0, point.cost) / top.value) * 80,
        }]
  )
)
/** The line comes steeply down to this dot: its price goes under it, not on the line. */
const isUnder = (i: number) => i > 0 && dots.value[i].y - dots.value[i - 1].y > 12
const line = computed(() => dots.value.map((dot, i) => `${i ? 'L' : 'M'}${dot.x},${dot.y}`).join(''))
const inWords = computed(() =>
  dots.value.map((dot) => tx('{0}: {1} a litre', [dot.year, formatMoney(dot.cost)])).join(', ')
)
const litres = (amount: number) => `${shownNumber(amount, { atMost: 0 })} L`

const hint = computed(() =>
  share.value === 'everything'
    ? tx('Everything you have bought up to then, shared over every litre brewed up to then. Water, gas and electricity are not in it.')
    : tx('Malt, hops, yeast and additions bought up to then, shared over every litre brewed up to then.')
)
const before = computed(() => props.summary.brewed.before_first_order)

const scroller = ref<HTMLElement | null>(null)
onMounted(() => { if (scroller.value) scroller.value.scrollLeft = scroller.value.scrollWidth })
</script>

<template>
  <Card data-test="litres">
    <CardHeader class="pb-2">
      <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="lucide:beer" class="h-4 w-4" />What a litre has cost so far
        </CardTitle>
        <div v-if="dots.length" class="flex gap-2" role="group" aria-label="What is counted">
          <Button
            :variant="share === 'everything' ? 'default' : 'outline'" size="sm"
            :aria-pressed="share === 'everything'" @click="share = 'everything'">Everything</Button>
          <Button
            :variant="share === 'ingredients' ? 'default' : 'outline'" size="sm"
            :aria-pressed="share === 'ingredients'" @click="share = 'ingredients'">Ingredients only</Button>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <p v-if="!dots.length" class="text-sm text-muted-foreground">
        Once you have brewed a batch, you see here what a litre of it has cost.
      </p>
      <template v-else>
        <p class="text-sm text-muted-foreground">
          {{ hint }}
          <span v-if="before.litres > 0" data-test="before">{{ tx('{0} L brewed before your first order here are not counted.', [shownNumber(before.litres, { atMost: 0 })]) }}</span>
        </p>
        <div ref="scroller" class="mt-3 overflow-x-auto">
          <div :style="{ minWidth: `${points.length * 3}rem` }">
            <div class="relative h-44 border-b" role="img" :aria-label="inWords">
              <svg class="absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                <path
                  :d="line" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"
                  vector-effect="non-scaling-stroke"
                  :class="share === 'everything' ? 'text-primary' : 'text-[hsl(var(--malt))]'" />
              </svg>
              <template v-for="(dot, i) in dots" :key="dot.year">
                <span
                  class="absolute h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-card"
                  :class="share === 'everything' ? 'bg-[hsl(var(--primary-text))]' : 'bg-[hsl(var(--malt))]'"
                  :style="{ left: `${dot.x}%`, top: `${dot.y}%` }"></span>
                <span
                  class="absolute -translate-x-1/2 whitespace-nowrap text-xs font-semibold tabular-nums sm:text-sm"
                  :class="isUnder(i) ? 'pt-2' : '-translate-y-full pb-2'"
                  :style="{ left: `${dot.x}%`, top: `${dot.y}%` }" :data-test="`litre-${dot.year}`">{{ formatMoney(dot.cost) }}</span>
              </template>
            </div>
            <div class="grid pt-1.5 text-center text-xs sm:text-sm" :style="{ gridTemplateColumns: `repeat(${points.length}, minmax(0, 1fr))` }">
              <div v-for="point in points" :key="point.year">
                <div>{{ point.year }}</div>
                <div class="text-muted-foreground" :data-test="`brewed-${point.year}`">{{ litres(point.litres) }}</div>
              </div>
            </div>
          </div>
        </div>
      </template>
    </CardContent>
  </Card>
</template>
