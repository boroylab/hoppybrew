<script setup lang="ts">
/** One pack's price in a shop, and what it has to be read with (#416). */
import { computed } from 'vue'
import { useCataloguePrice } from '@/composables/useCataloguePrice'
import type { CatalogueOffer } from '@/composables/useSupplierProducts'
import { formatDate } from '@/lib/dates'
import { tx } from '@/lib/translate'

const props = defineProps<{
  offer: CatalogueOffer
  /** Say who made it: the shops sell different makers'. */
  maker?: boolean
}>()

const { compared, asked } = useCataloguePrice()
const price = computed(() => asked(props.offer))
/** What 100 g or a kilogram comes to, when the pack is another size. */
const per = computed(() => {
  const { per: by, pack } = props.offer
  if (!by || pack[by.unit] === by.amount) return null
  const one = compared(props.offer)
  return { amount: one.amount, per: one.per }
})
const FORMS: Record<string, string> = { cones: tx('Whole cones##product'), cryo: tx('Cryo##product') }
const said = computed(() => [
  props.offer.label ?? '',
  props.maker && props.offer.maker !== props.offer.shop ? props.offer.maker ?? '' : '',
  FORMS[props.offer.form ?? ''] ?? '',
  props.offer.harvest && !props.offer.old ? tx('Harvest {0}', [props.offer.harvest]) : '',
  props.offer.best_before && !props.offer.past ? tx('Best before {0}', [formatDate(props.offer.best_before)]) : '',
].filter(Boolean))
const warned = computed(() => [
  props.offer.old ? tx('Harvest {0}', [props.offer.harvest]) : '',
  props.offer.past ? tx('Past its best-before {0}', [formatDate(props.offer.best_before)]) : '',
  props.offer.gone ? tx('No longer sold') : props.offer.in_stock ? '' : tx('Not in stock'),
  props.offer.inactive ? tx('Deactivated shop, the price may be old') : '',
  props.offer.eur === null ? tx('No exchange rate') : '',
].filter(Boolean))
</script>

<template>
  <div class="ml-auto w-fit rounded-md px-1 py-1 text-right" :class="{ 'bg-good/15': offer.lowest }" :data-testid="offer.lowest ? 'offer-lowest' : 'offer'">
    <p class="whitespace-nowrap" :class="offer.lowest ? 'font-bold text-good' : 'font-medium'">{{ price.display }}</p>
    <p v-if="offer.lowest" class="text-xs font-semibold text-good">Lowest price</p>
    <p v-if="price.original" class="whitespace-nowrap text-xs text-muted-foreground">{{ price.original }}</p>
    <p v-if="per" class="text-xs text-muted-foreground">
      <span class="whitespace-nowrap">{{ per.amount }}</span> <span class="whitespace-nowrap">{{ per.per }}</span>
    </p>
    <p v-for="one in said" :key="one" class="text-xs text-muted-foreground">{{ one }}</p>
    <p v-for="one in warned" :key="one" class="text-xs font-medium text-warn">{{ one }}</p>
  </div>
</template>
