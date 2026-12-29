<script setup lang="ts">
/**
 * The product view's "Supplier Information" card: the supplier, its website,
 * the currency and the product's page on the shop. Extracted from
 * pages/products/[id]/index.vue (#66).
 */
import { computed } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { ScrapingSupplier, SupplierProduct } from '@/composables/useSupplierScraper'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { formatProductDate } from '@/composables/productDetail'
import { safeExternalUrl } from '@/lib/safeUrl'

const props = defineProps<{
  product: SupplierProduct
  supplier: ScrapingSupplier | null | undefined
}>()

const { getCountryFlag } = useSupplierScraper()
const website = computed(() => safeExternalUrl(props.supplier?.website_url))
const productPage = computed(() => safeExternalUrl(props.product.product_url))
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <CardTitle class="text-xl">Supplier Information</CardTitle>
    </CardHeader>
    <CardContent class="space-y-1">
      <div class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Supplier</span>
        <span class="font-medium">
          {{ getCountryFlag(supplier?.country_code ?? '') }}
          {{ supplier?.name || 'Unknown' }}
        </span>
      </div>
      <div class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Website</span>
        <a
          v-if="website" :href="website" target="_blank" rel="noopener noreferrer"
          class="relative text-primary hover:underline pointer-coarse:after:absolute pointer-coarse:after:-inset-y-2 pointer-coarse:after:inset-x-0">
          Visit Website
          <Icon name="lucide:external-link" class="w-3 h-3 inline ml-1" />
        </a>
        <span v-else class="text-muted-foreground">N/A</span>
      </div>
      <div class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Currency</span>
        <span class="font-medium">{{ product.currency || supplier?.currency || 'EUR' }}</span>
      </div>
      <div class="flex justify-between gap-3 py-2 border-b">
        <span class="text-muted-foreground">Price last read</span>
        <span class="font-medium">{{ formatProductDate(product.last_seen_at) }}</span>
      </div>
      <div class="flex justify-between py-2">
        <span class="text-muted-foreground">Product Page</span>
        <a
          v-if="productPage" :href="productPage" target="_blank" rel="noopener noreferrer"
          class="relative text-primary hover:underline pointer-coarse:after:absolute pointer-coarse:after:-inset-y-2 pointer-coarse:after:inset-x-0">
          View on Site
          <Icon name="lucide:external-link" class="w-3 h-3 inline ml-1" />
        </a>
        <span v-else class="text-muted-foreground">N/A</span>
      </div>
    </CardContent>
  </Card>
</template>
