<script setup lang="ts">
/**
 * What can take the product's place and is for sale (#416), the nearest
 * first, from the same list "Make it mine" offers its swaps from.
 */
import CataloguePicture from '@/components/products/CataloguePicture.vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useCataloguePrice } from '@/composables/useCataloguePrice'
import type { CatalogueProduct } from '@/composables/useSupplierProducts'
import { tx } from '@/lib/translate'

defineProps<{ items: CatalogueProduct['replacements'] }>()

const { compared } = useCataloguePrice()
const FITS: Record<string, string> = {
  same: tx('The same strain'), close: tx('Close to it'), makeshift: tx('If there is nothing closer'),
}
</script>

<template>
  <Card v-if="items.length" data-testid="product-replacements">
    <CardHeader class="pb-3">
      <CardTitle class="text-xl">Can replace it</CardTitle>
    </CardHeader>
    <CardContent>
      <ul class="-mx-2">
        <li v-for="item in items" :key="item.id">
          <NuxtLink
            :to="`/products/${item.id}`"
            class="flex items-center gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
            <CataloguePicture :picture="item.picture" :subcategory="item.subcategory" class="h-11 w-11" />
            <span class="min-w-0 flex-1">
              <span class="block break-words font-medium leading-snug">{{ item.title }}</span>
              <span class="block text-sm text-muted-foreground">{{ FITS[item.fit] ?? '' }}</span>
            </span>
            <span v-if="item.lowest" class="shrink-0 text-right text-sm">
              <span class="block font-semibold tabular-nums">{{ compared(item.lowest).amount }}</span>
              <span class="block text-muted-foreground">{{ compared(item.lowest).per }}</span>
            </span>
          </NuxtLink>
        </li>
      </ul>
    </CardContent>
  </Card>
</template>
