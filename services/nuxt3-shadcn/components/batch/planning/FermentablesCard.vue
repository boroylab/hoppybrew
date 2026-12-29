<script setup lang="ts">
import { computed } from 'vue'
import { plural } from '~/lib/plural'
/**
 * The Fermentables card of the planning phase (#23): amounts, share of the
 * grist, colour, what is on hand and on order, and the shopping-list actions.
 *
 * Extracted from BatchPlanningPhase.vue (#66). The rows belong to
 * `useBatchIngredientRows` in the parent and come in as `v-model:rows`: the
 * amount inputs edit a row in place, exactly as they did before the split.
 * Everything else is an event for the parent: `amount-input` (the input's
 * own handler, which re-derives the percentages), `amount-commit` (the box
 * was left with a new value: the parent saves it, #604), `pair`, `order`,
 * `remove-order`, `quick-mark`, `quick-unmark`.
 *
 * A must (`must`, for a cider batch: lib/beverageTypes.ts) is the same table
 * read differently, like the recipe page's block (`lib/must.ts`). A juice row
 * is litres and shows its gravity; a weighed row shows the share of it that
 * is sugar; the share of the grist and the malt colour have no column.
 * `sources` are the batch's own fermentable rows, which say which row is
 * which. Stock and the shopping list count kilograms of malt, so a litre row
 * has neither: its on-hand, status and action cells are empty.
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import StockHint from '@/components/batch/planning/StockHint.vue'
import type { FermentablePlanningRow } from '@/composables/useBatchIngredientRows'
import { colourUnitLabel, useColourUnit } from '@/composables/useColourUnit'
import { storedColourIn, storedColourToEbc } from '@/lib/colour'
import { maltSwatch } from '@/lib/beerColor'
import { PRESERVATIVE_WARNING, isLitres, type BatchMustRow } from '@/lib/must'
import { decimalMark } from '@/lib/numbers'
import { tx } from '@/lib/translate'

const props = withDefaults(
  defineProps<{
    /** Total grain weight in kg, already formatted. */
    weight: string
    needShoppingCount: number
    onOrderCount: number
    /** A viewer: the amounts are shown, not edited (the API refuses the write). */
    readOnly?: boolean
    /** The rows are a must: juice in litres, sugar and sweeteners by weight. */
    must?: boolean
    title?: string
    /** The batch's `inventory_fermentables`, read for a must's row details. */
    sources?: readonly BatchMustRow[] | null
  }>(),
  { must: false, title: tx('Fermentables'), sources: null }
)

const rows = defineModel<FermentablePlanningRow[]>('rows', { required: true })

const emit = defineEmits<{
  'amount-input': [idx: number, event: Event]
  'amount-commit': [idx: number, event: Event]
  /** The "on order" box was left with a new amount (#628). */
  'order-amount-commit': [idx: number, event: Event]
  pair: [name: string, type: string, currentProductId: number | undefined]
  /** Which stock the ingredient is; null for "not this one" (#250). */
  'choose-stock': [name: string, stockItemId: number | null]
  order: [idx: number]
  'remove-order': [idx: number]
  'quick-mark': [idx: number]
  'quick-unmark': [idx: number]
}>()

// A must's row details, from the batch's own row of the same id.
const sourceOf = (ferm: FermentablePlanningRow): BatchMustRow | undefined =>
  props.must && ferm.batch_item_id != null
    ? (props.sources ?? []).find((row) => row.id != null && Number(row.id) === ferm.batch_item_id)
    : undefined
/** A juice: measured in litres, with no stock or shopping list behind it. */
const inLitres = (ferm: FermentablePlanningRow) => {
  const source = sourceOf(ferm)
  return !!source && isLitres(source)
}
const unitOf = (ferm: FermentablePlanningRow) => (inLitres(ferm) ? 'L' : 'kg')
/** "SG 1.050" for a juice, "100% sugar" for what is weighed. */
const strengthOf = (ferm: FermentablePlanningRow) => {
  const source = sourceOf(ferm)
  if (!source) return '—'
  if (isLitres(source)) return source.potential ? `SG ${decimalMark(source.potential.toFixed(3))}` : '—'
  return source.yield_ ? tx('{0}% sugar', [decimalMark(source.yield_)]) : '—'
}
/** "20 L juice + 1 kg weighed": a must's total is two amounts. */
const mustTotal = computed(() => {
  let litres = 0
  let kg = 0
  for (const ferm of rows.value) {
    if (inLitres(ferm)) litres += Number(ferm.amount) || 0
    else kg += Number(ferm.amount) || 0
  }
  const parts = []
  if (litres > 0) parts.push(`${decimalMark(Number(litres.toFixed(2)))} L`)
  if (kg > 0) parts.push(`${decimalMark(Number(kg.toFixed(2)))} kg`)
  return parts.join(' + ') || '0 L'
})

// Get stock text color class
const getStockClass = (ferm: FermentablePlanningRow) => {
  if (ferm.stockNote) return 'text-muted-foreground'
  if (ferm.stockAmount >= ferm.amount) {
    return 'text-good'
  }
  if (ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) >= ferm.amount) {
    return 'text-neutral'
  }
  // red-700, not red-600: a short row is tinted `bg-bad/10`, and red-600 on
  // that tint is 4.4:1 (red-700 is 5.9:1).
  return 'text-destructive'
}

// The row's `color` is the batch fermentable's, stored in SRM. It is shown in
// the unit chosen in Settings (#412); the swatch takes EBC (#427).
const colourUnit = useColourUnit()
const grainColourLabel = (stored?: number) => {
  const colour = storedColourIn(stored, colourUnit.value)
  return colour === null ? '—' : `${Math.round(colour)} ${colourUnitLabel(colourUnit.value)}`
}

const getGrainColor = (stored?: number) =>
  maltSwatch(storedColourToEbc(stored)) ?? 'hsl(var(--border))'
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2">
          <Icon :name="must ? 'mdi:food-apple' : 'mdi:grain'" class="h-5 w-5 text-malt" />
          {{ title }}
        </CardTitle>
        <div class="flex items-center gap-3">
          <span v-if="must" class="text-sm text-muted-foreground" data-testid="must-total">Total: <strong>{{ mustTotal }}</strong></span>
          <span v-else class="text-sm text-muted-foreground">Total: <strong>{{ decimalMark(weight) }}kg</strong></span>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <div class="overflow-x-auto">
        <table class="w-full text-sm max-sm:block">
          <thead class="max-sm:hidden">
            <tr class="border-b text-left">
              <th class="pb-2 font-medium text-muted-foreground">Ingredient</th>
              <th class="pb-2 font-medium text-muted-foreground text-right">Required</th>
              <th v-if="must" class="pb-2 font-medium text-muted-foreground text-right">Strength</th>
              <template v-else>
                <th class="pb-2 font-medium text-muted-foreground text-right">%</th>
                <th class="pb-2 font-medium text-muted-foreground text-right">Color</th>
              </template>
              <th class="pb-2 font-medium text-muted-foreground text-right">On Hand</th>
              <th class="pb-2 font-medium text-muted-foreground text-center">Status</th>
              <th class="pb-2 font-medium text-muted-foreground text-center">Action</th>
            </tr>
          </thead>
          <tbody class="max-sm:block">
            <tr 
              v-for="(ferm, idx) in rows" 
              :key="idx"
              class="border-b last:border-0 max-sm:flex max-sm:flex-wrap max-sm:items-center max-sm:gap-x-3 max-sm:gap-y-1 max-sm:px-2 max-sm:py-2"
              :class="inLitres(ferm) ? {} : {
                'bg-bad/10': ferm.stockAmount < ferm.amount && !ferm.onOrder && !ferm.stockNote,
                'bg-neutral/10': ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) >= ferm.amount,
                'bg-warn/10': ferm.onOrder && !ferm.orderNote && (ferm.stockAmount + ferm.orderAmount) < ferm.amount
              }"
            >
              <td class="py-2 max-sm:min-w-0 max-sm:grow max-sm:basis-[calc(100%-4.5rem)] max-sm:p-0">
                <div class="flex items-center gap-2">
                  <div
                    v-if="!must"
                    class="w-3 h-3 shrink-0 rounded-full border"
                    :style="{ backgroundColor: getGrainColor(ferm.color) }"
                  ></div>
                  <button
                    :disabled="readOnly"
                    class="font-medium enabled:hover:underline text-left flex items-center gap-1 pointer-coarse:min-h-10 pointer-coarse:min-w-10"
                    :title="ferm.supplierProductId ? `Linked to product #${ferm.supplierProductId} · click to change` : `Click to link a supplier product`"
                    @click="emit('pair', ferm.name, 'fermentable', ferm.supplierProductId)"
                  >
                    {{ ferm.name }}
                    <Icon v-if="ferm.supplierProductId" name="lucide:link" class="h-3 w-3 text-good flex-shrink-0" />
                    <Icon v-else name="lucide:link-2-off" class="h-3 w-3 text-muted-foreground/50 flex-shrink-0" />
                  </button>
                </div>
                <span class="text-xs text-muted-foreground">{{ tx(ferm.type || '') }}</span>
                <!-- A must: what the juice's label says, and a sweetener the
                     yeast leaves alone (the recipe page's badges). -->
                <span v-if="sourceOf(ferm)" class="ml-1 inline-flex flex-wrap gap-1 align-middle">
                  <Badge v-if="sourceOf(ferm)?.pasteurised" variant="outline" class="text-xs">pasteurised</Badge>
                  <Badge
                    v-if="sourceOf(ferm)?.has_preservatives"
                    variant="outline"
                    class="text-xs border-warn/40 text-warn"
                    :title="PRESERVATIVE_WARNING"
                    data-testid="must-row-preservatives"
                  >
                    <Icon name="lucide:alert-triangle" class="mr-1 h-3 w-3" />
                    preservatives
                  </Badge>
                  <Badge v-if="sourceOf(ferm)?.not_fermentable" variant="outline" class="text-xs">not fermented</Badge>
                </span>
                <StockHint v-if="!inLitres(ferm)" :row="ferm" :read-only="readOnly" @choose="emit('choose-stock', ferm.name, $event)" />
              </td>
              <td class="py-2 text-right max-sm:order-1 max-sm:p-0">
                <div class="flex items-center justify-end gap-1">
                  <Input 
                    v-model.number="ferm.amount"
                    type="number"
                    step="0.1"
                    min="0"
                    data-testid="fermentable-amount"
                    :aria-label="`${ferm.name} amount in ${unitOf(ferm)}`"
                    :disabled="readOnly"
                    class="h-7 w-20 text-sm text-right font-medium [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                    @input="emit('amount-input', idx, $event)"
                    @change="emit('amount-commit', idx, $event)"
                  />
                  <span class="text-muted-foreground w-6">{{ unitOf(ferm) }}</span>
                </div>
              </td>
              <td v-if="must" class="py-2 text-right whitespace-nowrap max-sm:order-1 max-sm:p-0" data-testid="must-row-strength">{{ strengthOf(ferm) }}</td>
              <template v-else>
                <td class="py-2 text-right max-sm:order-1 max-sm:p-0">{{ decimalMark(ferm.percentage) }}%</td>
                <td class="py-2 text-right max-sm:order-1 max-sm:p-0">{{ grainColourLabel(ferm.color) }}</td>
              </template>
              <!-- A juice has no stock or shopping list behind it. -->
              <td v-if="inLitres(ferm)" colspan="3" class="py-2 text-center text-xs text-muted-foreground max-sm:order-1 max-sm:p-0" data-testid="must-row-untracked">
                not tracked in stock
              </td>
              <template v-else>
              <td class="py-2 text-right max-sm:order-1 max-sm:p-0">
                <div class="flex flex-col items-end max-sm:flex-row max-sm:items-center max-sm:gap-1">
                  <span class="text-xs font-normal text-muted-foreground sm:hidden">On Hand</span>
                  <span :class="getStockClass(ferm)">
                    {{ ferm.taken ? ferm.takenNote ?? 'Taken' : ferm.stockNote ?? `${decimalMark(ferm.stockAmount)}kg` }}
                  </span>
                  <div v-if="ferm.onOrder" class="flex items-center gap-1 mt-1 max-sm:mt-0">
                    <span class="text-xs text-neutral">+</span>
                    <!-- Saved on the shopping list when the box is left (#628). -->
                    <Input
                      v-if="!ferm.orderNote || ferm.savedOrderAmount"
                      v-model.number="ferm.orderAmount"
                      type="number"
                      step="0.1"
                      min="0"
                      data-testid="fermentable-order-amount"
                      :aria-label="`${ferm.name} on order, in kg`"
                      :disabled="readOnly"
                      class="h-5 w-14 text-xs text-right text-neutral [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                      @change="emit('order-amount-commit', idx, $event)"
                    />
                    <span v-if="!ferm.orderNote || ferm.savedOrderAmount" class="text-xs text-neutral">kg</span>
                    <span v-if="ferm.orderNote" class="text-xs text-neutral">{{ ferm.orderNote }}</span>
                  </div>
                </div>
              </td>
              <td class="py-2 text-center max-sm:order-1 max-sm:p-0">
                <div class="flex items-center justify-center">
                  <!-- Sufficient stock -->
                  <Badge 
                    v-if="ferm.stockAmount >= ferm.amount"
                    variant="default"
                    class="text-xs bg-good text-good-foreground"
                  >
                    <Icon name="mdi:check" class="h-3 w-3" />
                  </Badge>
                  <!-- On order and will be sufficient -->
                  <Badge
                    v-else-if="ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) >= ferm.amount"
                    variant="default"
                    class="text-xs bg-neutral text-neutral-foreground"
                    :class="{ 'cursor-pointer hover:bg-neutral/90': !readOnly }"
                    :title="readOnly ? 'On order' : 'On order — click to unmark'"
                    @click="readOnly || emit('quick-unmark', idx)"
                  >
                    <Icon name="mdi:truck-delivery" class="h-3 w-3 mr-1" />
                    Incoming
                  </Badge>
                  <!-- A pack of a size nobody knows -->
                  <Badge
                    v-else-if="ferm.onOrder && ferm.orderNote" variant="outline" class="text-xs"
                    title="The size of the pack on order is not known, so check yourself whether it is enough."
                  >
                    Check
                  </Badge>
                  <!-- On order but still not enough -->
                  <Badge
                    v-else-if="ferm.onOrder"
                    variant="default"
                    class="text-xs bg-warn text-warn-foreground"
                    :class="{ 'cursor-pointer hover:bg-warn/90': !readOnly }"
                    :title="readOnly ? 'On order but still short' : 'On order but still short — click to unmark'"
                    @click="readOnly || emit('quick-unmark', idx)"
                  >
                    <Icon name="mdi:truck-delivery" class="h-3 w-3 mr-1" />
                    -{{ decimalMark((ferm.amount - ferm.stockAmount - ferm.orderAmount).toFixed(2)) }}kg
                  </Badge>
                  <!-- In another unit: nobody but the brewer can tell -->
                  <Badge
                    v-else-if="ferm.stockNote"
                    variant="outline"
                    class="text-xs"
                    title="It is counted in another unit, so check yourself whether it is enough."
                  >
                    Check
                  </Badge>
                  <!-- Not enough, not on order -->
                  <Badge
                    v-else
                    variant="destructive"
                    class="text-xs"
                    :class="{ 'cursor-pointer hover:bg-bad/90': !readOnly }"
                    :title="readOnly ? 'Missing' : 'Missing — click to mark as ordered'"
                    @click="readOnly || emit('quick-mark', idx)"
                  >
                    -{{ decimalMark((ferm.amount - ferm.stockAmount).toFixed(2)) }}kg
                  </Badge>
                </div>
              </td>
              <td class="py-2 text-center max-sm:p-0">
                <Button
                  v-if="!readOnly && !ferm.onOrder"
                  variant="ghost"
                  size="sm"
                  class="h-7 w-7 p-0"
                  @click="emit('order', idx)"
                  :title="tx('Add {0} to shopping list', [ferm.name])"
                >
                  <Icon name="mdi:cart-plus" class="h-4 w-4 text-muted-foreground hover:text-primary" />
                </Button>
                <Button
                  v-else-if="!readOnly"
                  variant="ghost"
                  size="sm"
                  class="h-7 w-7 p-0"
                  @click="emit('remove-order', idx)"
                  :title="tx('Remove {0} from shopping list', [ferm.name])"
                >
                  <Icon name="mdi:cart-remove" class="h-4 w-4 text-neutral hover:text-destructive" />
                </Button>
              </td>
              </template>
            </tr>
          </tbody>
        </table>
      </div>
      <!-- Inventory Summary -->
      <div v-if="needShoppingCount > 0" class="mt-3 p-2 bg-warn/10 rounded-lg border border-warn/40">
        <div class="flex items-center gap-2 text-warn">
          <Icon name="mdi:alert" class="h-4 w-4" />
          <span class="text-sm font-medium">Missing {{ plural(needShoppingCount, 'ingredient') }} for this batch</span>
        </div>
      </div>
      <!-- On Order Summary -->
      <div v-if="onOrderCount > 0" class="mt-3 p-2 bg-neutral/10 rounded-lg border border-neutral/40">
        <div class="flex items-center gap-2 text-neutral">
          <Icon name="mdi:truck-delivery" class="h-4 w-4" />
          <span class="text-sm font-medium">{{ plural(onOrderCount, 'item') }} on shopping list / incoming</span>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
