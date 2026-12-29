<script setup lang="ts">
/**
 * One product in the list (#416): its picture, name and makers, the lowest
 * price of all shops, and how many shops have it. The whole card opens it.
 */
import { computed } from 'vue'
import CataloguePicture from '@/components/products/CataloguePicture.vue'
import { useCataloguePrice } from '@/composables/useCataloguePrice'
import type { CatalogueCard } from '@/composables/useSupplierProducts'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

const props = defineProps<{
  product: CatalogueCard
  /** Its category, shown when no maker is known. */
  category?: string
  /** What the shops have in stock is not known for what they no longer sell. */
  gone?: boolean
  /** The shop the list is narrowed to: the price may be another one's. */
  shopId?: number
}>()

const { compared } = useCataloguePrice()
const price = computed(() => (props.product.lowest ? compared(props.product.lowest) : null))
const under = computed(() => {
  const { makers } = props.product
  if (!makers.length) return props.category ?? ''
  const named = makers.slice(0, 2).join(', ')
  return makers.length > 2 ? tx('{0} and others', [named]) : named
})
const elsewhere = computed(() => {
  const { lowest } = props.product
  return props.shopId && lowest && lowest.supplier_id !== props.shopId ? lowest.shop : ''
})
const shops = computed(() =>
  props.product.shops > 1 ? plural(props.product.shops, 'shop') : props.product.shop ?? '')
</script>

<template>
  <NuxtLink
    :to="`/products/${product.id}`" data-testid="catalogue-card"
    class="grid h-full grid-cols-[84px_minmax(0,1fr)] grid-rows-[1fr_auto] gap-x-3.5 rounded-xl border bg-card p-3.5 text-card-foreground transition-shadow hover:border-primary hover:ring-1 hover:ring-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
    <CataloguePicture :picture="product.picture" :subcategory="product.subcategory" class="h-[84px] w-[84px]" />
    <div class="min-w-0">
      <h3 class="break-words text-[17px] font-semibold leading-snug">{{ product.title }}</h3>
      <p v-if="under" class="text-sm text-muted-foreground">{{ under }}</p>
      <p v-if="!gone && product.lowest && !product.in_stock" class="text-sm text-warn">Not in stock</p>
    </div>
    <div class="col-span-2 mt-3 flex flex-wrap items-baseline justify-between gap-x-3 border-t pt-2.5 text-sm">
      <p v-if="price" class="flex flex-wrap items-baseline gap-x-1.5">
        <span class="text-xl font-bold tabular-nums">{{ price.amount }}</span>
        <span v-if="price.per" class="text-muted-foreground">{{ price.per }}</span>
      </p>
      <p v-else class="text-muted-foreground">No shop shows a price</p>
      <p :class="product.shops > 1 ? 'font-semibold text-good' : 'text-muted-foreground'">{{ shops }}</p>
      <p v-if="elsewhere" class="w-full text-muted-foreground">{{ tx('This price is at {0}', [elsewhere]) }}</p>
    </div>
  </NuxtLink>
</template>
