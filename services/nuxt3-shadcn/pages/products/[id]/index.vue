<script setup lang="ts">
/**
 * A product's page (#416): what every shop asks for it, over the width of the
 * screen, with what is at home, what can replace it and what goes with it
 * beside that. The address is a shop's listing; the shop's own details of it
 * (its sizes, text and price history) follow under the prices.
 *
 * `useProductDetail` loads and holds everything (#66); the parts are in
 * components/products/detail/.
 */
import ProductAddToListDialog from '@/components/products/detail/ProductAddToListDialog.vue'
import ProductDetailHeader from '@/components/products/detail/ProductDetailHeader.vue'
import ProductGoesWithCard from '@/components/products/detail/ProductGoesWithCard.vue'
import ProductInfoCard from '@/components/products/detail/ProductInfoCard.vue'
import ProductInventoryCard from '@/components/products/detail/ProductInventoryCard.vue'
import ProductNames from '@/components/products/detail/ProductNames.vue'
import ProductPriceHistoryCard from '@/components/products/detail/ProductPriceHistoryCard.vue'
import ProductPricesCard from '@/components/products/detail/ProductPricesCard.vue'
import ProductReplacementsCard from '@/components/products/detail/ProductReplacementsCard.vue'
import ProductSupplierCard from '@/components/products/detail/ProductSupplierCard.vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useProductDetail } from '@/composables/useProductDetail'
import { useProductGoesWith } from '@/composables/useProductGoesWith'

definePageMeta({ layout: 'default' })

const route = useRoute()
const productId = parseInt(route.params.id as string)

const {
  loading, error, product, supplier, priceHistory,
  catalogue, catalogueLoading, catalogueError, setApart,
  linkedStockItems, inventoryLoading, inventoryError, inventorySummary, getSupplierName,
  editableAliases, newAlias, savingAliases, addAliasFromInput, removeAlias,
  showAddDialog, addingToList, packs, packToAdd, shoppingListQuantity, shoppingListPriority, shoppingListReason,
  openAddToListDialog, handleAddToShoppingList,
  canAct, deleting, detailsNeedRefresh, refreshingDetails, refreshDetails, handleEdit, handleDelete, handleBack,
} = useProductDetail(productId)
const { readOnly } = useCurrentUser()

// What goes with it (#712): a suggestion, loaded beside the product.
const { items: goesWith, loading: goesWithLoading, error: goesWithError, load: loadGoesWith } = useProductGoesWith()
onMounted(() => {
  if (Number.isFinite(productId)) loadGoesWith(productId)
})
</script>

<template>
  <div class="w-full space-y-6 py-6">
    <ProductDetailHeader
      :product="product" :catalogue="catalogue" :ready="canAct && !deleting" :refreshing="refreshingDetails"
      @back="handleBack" @add-to-list="openAddToListDialog()" @refresh-details="refreshDetails" @edit="handleEdit"
      @delete="handleDelete" />

    <div v-if="loading" class="flex items-center justify-center py-12" role="status">
      <Icon name="lucide:loader-2" class="h-8 w-8 animate-spin text-muted-foreground" aria-hidden="true" />
      <span class="sr-only">Loading…</span>
    </div>

    <Alert v-else-if="error" variant="destructive">
      <Icon name="lucide:alert-circle" class="h-4 w-4" />
      <AlertTitle>Error</AlertTitle>
      <AlertDescription>{{ error }}</AlertDescription>
    </Alert>

    <div v-else-if="product" class="grid items-start gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(17rem,1fr)]">
      <div class="min-w-0 space-y-6">
        <Alert v-if="catalogueError" variant="destructive">
          <Icon name="lucide:alert-circle" class="h-4 w-4" />
          <AlertTitle>Error</AlertTitle>
          <AlertDescription>{{ catalogueError }}</AlertDescription>
        </Alert>
        <ProductPricesCard v-else-if="catalogue" :catalogue="catalogue">
          <ProductNames
            :catalogue="catalogue" :read-only="readOnly" @list="(one) => openAddToListDialog(one.listing_id)"
            @apart="setApart" />
        </ProductPricesCard>
        <Card v-else-if="catalogueLoading"><CardContent class="p-6 text-muted-foreground">Loading the prices…</CardContent></Card>
      </div>

      <!-- After the prices on a phone; beside everything on a wide screen -->
      <aside class="min-w-0 space-y-6 xl:row-span-2">
        <ProductInventoryCard
          :items="linkedStockItems" :loading="inventoryLoading" :error="inventoryError" :summary="inventorySummary" />
        <ProductReplacementsCard :items="catalogue?.replacements ?? []" />
        <ProductGoesWithCard
          :items="goesWith" :loading="goesWithLoading" :error="goesWithError" :supplier-name="getSupplierName" />
      </aside>

      <section class="min-w-0 space-y-6" aria-labelledby="from-the-shop">
        <div>
          <h2 id="from-the-shop" class="text-xl font-semibold">From {{ supplier?.name || getSupplierName(product.supplier_id) }}</h2>
          <p class="break-words text-muted-foreground">{{ product.name }}</p>
          <!-- Read from the shop on request only, never on a view (#681) -->
          <p v-if="detailsNeedRefresh && !readOnly" data-testid="details-missing" class="mt-1 text-sm text-muted-foreground">
            Some details are missing or untranslated. “Read the shop’s page again” in the menu above fetches them.
          </p>
        </div>
        <Card v-if="product.description">
          <CardHeader class="pb-3"><CardTitle class="text-xl">Description</CardTitle></CardHeader>
          <CardContent>
            <p class="whitespace-pre-line text-muted-foreground">{{ product.description }}</p>
          </CardContent>
        </Card>
        <div class="grid items-start gap-6 md:grid-cols-2">
          <ProductInfoCard
            v-model:new-alias="newAlias" :product="product" :aliases="editableAliases" :saving-aliases="savingAliases"
            @add-alias="addAliasFromInput" @remove-alias="removeAlias" />
          <div class="space-y-6">
            <ProductSupplierCard :product="product" :supplier="supplier" />
            <ProductPriceHistoryCard :price-history="priceHistory" />
          </div>
        </div>
      </section>
    </div>

    <ProductAddToListDialog
      v-model:open="showAddDialog" v-model:quantity="shoppingListQuantity" v-model:priority="shoppingListPriority"
      v-model:reason="shoppingListReason" v-model:pack="packToAdd" :packs="packs"
      :product-name="catalogue?.title ?? product?.name" :adding="addingToList" @add="handleAddToShoppingList" />
  </div>
</template>
