<script setup lang="ts">
/**
 * What every shop asks for every size of the product (#416): shops down,
 * sizes across, the lowest price marked. On a phone each shop is a block with
 * its sizes under each other. What a price has to be read with (an old
 * harvest, whole cones, a best-before date) stands with it.
 */
import { computed } from 'vue'
import ProductPriceCell from '@/components/products/detail/ProductPriceCell.vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { CatalogueListing, CatalogueOffer, CatalogueProduct } from '@/composables/useSupplierProducts'
import { amountText, packSize } from '@/lib/cataloguePrice'
import { plural } from '@/lib/plural'
import { safeExternalUrl } from '@/lib/safeUrl'
import { tx } from '@/lib/translate'

const props = defineProps<{ catalogue: CatalogueProduct }>()

/** What its packs are compared by; empty: every pack is just a price. */
const unit = computed(() => props.catalogue.offers.find((offer) => offer.per)?.per?.unit ?? null)
/** The size a pack stands under; empty when no shop says it, or when it does not matter. */
const sizeOf = (offer: CatalogueOffer) => {
  const size = unit.value ? packSize(offer.pack) : null
  return size ? amountText(size.amount, size.unit) : ''
}
/** The sizes sold, the smallest first; those in another unit after them, and the unstated last. */
const sizes = computed(() => {
  const place = new Map(props.catalogue.offers.map((offer) => {
    const size = packSize(offer.pack)
    return [sizeOf(offer), size ? [size.unit === unit.value ? 0 : 1, size.amount] : [2, 0]] as const
  }))
  return [...place].sort(([, a], [, b]) => a[0]! - b[0]! || a[1]! - b[1]!).map(([text]) => text)
})
/** Who made each pack, when the shops sell different makers' (a hop's is who packed it). */
const saysMaker = computed(() => props.catalogue.makers.length > 1 || props.catalogue.subcategory === 'hops')
const sizeText = (size: string) => size || (unit.value ? tx('Size not stated') : tx('Price'))

const shops = computed(() => {
  // The offers come the best first, so the shops do too.
  const found = new Map<number, { id: number; name: string; url?: string; cells: CatalogueOffer[][] }>()
  for (const offer of props.catalogue.offers) {
    if (!found.has(offer.supplier_id)) {
      found.set(offer.supplier_id, {
        id: offer.supplier_id, name: offer.shop, url: safeExternalUrl(offer.url), cells: sizes.value.map(() => []),
      })
    }
    found.get(offer.supplier_id)!.cells[sizes.value.indexOf(sizeOf(offer))]!.push(offer)
  }
  return [...found.values()]
})

/** "Shop A and Shop B also sell it, but show no price." */
const silent = computed(() => {
  const priced = new Set(shops.value.map((shop) => shop.id))
  const names = [...new Set(props.catalogue.listings
    .filter((one: CatalogueListing) => !one.priced && !one.gone && !one.inactive && !priced.has(one.supplier_id)).map((one) => one.shop))]
  if (!names.length) return ''
  const list = names.join(', ')
  if (!shops.value.length) return tx('Sold by {0}.', [list])
  return tx('Also sold by {0}, without a price.', [list])
})
/** Counted as on the card: a shop that took it off is in the table, but does not sell it. */
const heading = computed(() =>
  shops.value.length ? tx('Prices in {0}', [plural(props.catalogue.priced_shops, 'shop')]) : tx('No shop shows a price'))
</script>

<template>
  <Card data-testid="product-prices">
    <CardHeader class="pb-3">
      <CardTitle class="text-xl">{{ heading }}</CardTitle>
    </CardHeader>
    <CardContent>
      <template v-if="shops.length">
        <div class="hidden overflow-x-auto sm:block">
          <table class="w-full border-collapse text-right tabular-nums">
            <thead>
              <tr class="border-b text-sm text-muted-foreground">
                <th scope="col" class="sticky left-0 bg-card py-2 pr-2 text-left align-bottom font-semibold">Shop</th>
                <th v-for="size in sizes" :key="size" scope="col" class="px-1 py-2 align-bottom font-semibold">{{ sizeText(size) }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="shop in shops" :key="shop.id" class="border-b align-top last:border-0">
                <th scope="row" class="sticky left-0 min-w-28 bg-card py-3 pr-2 text-left font-semibold">
                  {{ shop.name }}
                  <a
                    v-if="shop.url" :href="shop.url" target="_blank" rel="noopener noreferrer"
                    class="block w-fit whitespace-nowrap text-sm font-normal text-primary underline-offset-4 hover:underline pointer-coarse:py-2">Open in the shop</a>
                </th>
                <td v-for="(offers, i) in shop.cells" :key="sizes[i]" class="py-2">
                  <span v-if="!offers.length" class="px-1 text-muted-foreground" aria-label="Not sold in this size">–</span>
                  <ProductPriceCell v-for="(offer, n) in offers" :key="n" :offer="offer" :maker="saysMaker" />
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <ul class="divide-y sm:hidden">
          <li v-for="shop in shops" :key="shop.id" class="space-y-1 py-3 first:pt-0">
            <div class="flex items-baseline justify-between gap-3">
              <h3 class="font-semibold">{{ shop.name }}</h3>
              <a
                v-if="shop.url" :href="shop.url" target="_blank" rel="noopener noreferrer"
                class="py-2 text-sm text-primary underline-offset-4 hover:underline">Open in the shop</a>
            </div>
            <template v-for="(offers, i) in shop.cells" :key="sizes[i]">
              <div v-for="(offer, n) in offers" :key="n" class="flex items-start justify-between gap-3">
                <span class="py-1 text-muted-foreground">{{ sizeText(sizes[i]!) }}</span>
                <ProductPriceCell :offer="offer" :maker="saysMaker" />
              </div>
            </template>
          </li>
        </ul>
      </template>
      <p v-if="silent" class="text-muted-foreground" :class="{ 'mt-3 text-sm': shops.length }">{{ silent }}</p>
      <slot />
    </CardContent>
  </Card>
</template>
