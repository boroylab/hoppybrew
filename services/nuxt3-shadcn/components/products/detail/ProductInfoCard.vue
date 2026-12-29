<script setup lang="ts">
/**
 * The product view's "Product Information" card: category, package size,
 * price per unit, hop/malt specs, stock, external id, and the alias editor
 * (the aliases and their save live in useProductAliases on the page).
 * Extracted from pages/products/[id]/index.vue (#66).
 */
import { computed } from 'vue'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { productPackageSize, productUnitPrice } from '@/composables/productCatalog'
import { tx } from '@/lib/translate'
import type { SupplierProduct } from '@/composables/useSupplierScraper'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useCurrentUser } from '@/composables/useCurrentUser'

// A viewer may only read: no button that the server would refuse.
const { readOnly } = useCurrentUser()

const props = defineProps<{
  product: SupplierProduct
  aliases: string[]
  savingAliases: boolean
}>()
const newAlias = defineModel<string>('newAlias', { required: true })
const emit = defineEmits<{
  'add-alias': []
  'remove-alias': [alias: string]
}>()

const { formatPrice } = useSupplierScraper()
const unitPrice = computed(() => productUnitPrice(props.product, formatPrice))
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <CardTitle class="text-xl">Product Information</CardTitle>
    </CardHeader>
    <CardContent class="space-y-1">
      <div class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Category</span>
        <span class="font-medium capitalize">{{ tx(product.category || 'N/A') }}</span>
      </div>
      <div class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Package Size</span>
        <span class="font-medium">
          {{ productPackageSize(product) || 'N/A' }}
        </span>
      </div>
      <div v-if="unitPrice.price != null" class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Price per Unit</span>
        <span class="font-medium">{{ unitPrice.display }}</span>
      </div>
      <div v-if="product.alpha_acid" class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Alpha Acid</span>
        <span class="font-medium">{{ product.alpha_acid }}%</span>
      </div>
      <div v-if="product.harvest_year" class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Harvest Year</span>
        <span class="font-medium">{{ product.harvest_year }}</span>
      </div>
      <div v-if="product.ebc_color" class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">EBC Color</span>
        <span class="font-medium">{{ product.ebc_color }}</span>
      </div>
      <div
        v-if="product.stock_quantity !== undefined && product.stock_quantity !== null"
        class="flex justify-between py-2 border-b">
        <span class="text-muted-foreground">Stock Quantity</span>
        <span class="font-medium">{{ product.stock_quantity }}</span>
      </div>
      <div class="flex justify-between py-2">
        <span class="text-muted-foreground">External ID</span>
        <span class="font-medium">{{ product.external_product_id || 'N/A' }}</span>
      </div>
      <div class="pt-3 border-t space-y-2">
        <p class="text-sm text-muted-foreground">
          Aliases
          <span v-if="savingAliases" class="ml-2">Saving…</span>
        </p>
        <div class="flex flex-wrap justify-end gap-2">
          <Badge
            v-for="alias in aliases"
            :key="alias"
            variant="outline"
            class="text-xs"
          >
            <span>{{ alias }}</span>
            <button
              v-if="!readOnly"
              type="button"
              class="ml-2 text-muted-foreground hover:text-foreground"
              aria-label="Remove alias"
              @click="emit('remove-alias', alias)"
            >
              ×
            </button>
          </Badge>
        </div>
        <div v-if="!readOnly" class="flex gap-2">
          <Input
            v-model="newAlias"
            placeholder="Add alias (Enter)…"
            @keydown.enter.prevent="emit('add-alias')"
            @blur="emit('add-alias')"
          />
        </div>
      </div>
    </CardContent>
  </Card>
</template>
