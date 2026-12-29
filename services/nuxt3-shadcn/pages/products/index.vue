<script setup lang="ts">
/**
 * The Products page (#416): everything the shops sell in one list, one card
 * per product whatever each shop calls it. Categories, words, a shop and tags
 * narrow the same list, so what was found looks like what is browsed.
 *
 * `useCatalogue` keeps the choices, the page's address and the answer; the
 * parts are in components/products/.
 */
import ListEmptyState from '@/components/list/ListEmptyState.vue'
import ListPage from '@/components/list/ListPage.vue'
import CatalogueCard from '@/components/products/CatalogueCard.vue'
import CatalogueCategories from '@/components/products/CatalogueCategories.vue'
import CatalogueToolbar from '@/components/products/CatalogueToolbar.vue'
import ProductCatalogHeader from '@/components/products/ProductCatalogHeader.vue'
import ProductImportDialog from '@/components/products/ProductImportDialog.vue'
import ProductTagChips from '@/components/products/ProductTagChips.vue'
import { Button } from '@/components/ui/button'
import { supplierNameFor } from '@/composables/productCatalog'
import { categoryLabel, indexTaxonomy, subcategoryLabel } from '@/composables/productTaxonomy'
import { CATALOGUE_MOST, CATALOGUE_STEP, catalogueParams, useCatalogue } from '@/composables/useCatalogue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useProductCsvExport, useProductCsvImport } from '@/composables/useProductCsv'
import { useProductImageRefresh, type CatalogToast } from '@/composables/useProductImageRefresh'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { plural } from '@/lib/plural'

definePageMeta({ layout: 'default' })

const router = useRouter()
const route = useRoute()
const toast = useNuxtApp().$toast as CatalogToast | undefined
const { user, load: loadUser } = useCurrentUser()
const readOnly = computed(() => user.value?.role === 'viewer')
const { suppliers, fetchSuppliers, getCountryFlag, importCsv } = useSupplierScraper()

const {
  choices, typing, answer, loading, error, load, choose, clear, follow, narrowed, showMore, moreToShow, stop,
} = useCatalogue(route.query, (query) => router.replace({ query }))
onMounted(() => Promise.all([loadUser(), fetchSuppliers(), load()]))
onBeforeUnmount(stop)
watch(() => route.query, (query) => {
  if (route.path === '/products') follow(query)
})

// --- The list ---
const labels = computed(() => indexTaxonomy(answer.value?.tree))
const heading = computed(() => {
  if (!answer.value) return ''
  const { group, subcategory, typed } = choices.value
  return [
    plural(answer.value.total, 'product'),
    subcategory ? subcategoryLabel(labels.value, subcategory) : group ? categoryLabel(labels.value, group) : '',
    typed && `“${typed}”`,
  ].filter(Boolean).join(' · ')
})
/** What was looked for, and behind it what only mentions it. */
const sections = computed(() => {
  const products = answer.value?.products ?? []
  return [
    { key: 'found', products: products.filter((one) => !one.named) },
    { key: 'named', products: products.filter((one) => one.named) },
  ].filter((section) => section.products.length)
})
const empty = computed(() => answer.value?.total === 0 && !narrowed.value)
const nothing = computed(() => answer.value?.total === 0)

// Tags are the sizes and systems inside a category; over everything they would only be in the way.
const showTags = computed(() => Boolean(choices.value.group || choices.value.typed || choices.value.tags.length))
const toggleTag = (tag: string) => {
  const { tags } = choices.value
  choose({ tags: tags.includes(tag) ? tags.filter((one) => one !== tag) : [...tags, tag] })
}

// --- The menu ---
const { exporting, exportToCsv } = useProductCsvExport({
  params: () => catalogueParams(choices.value),
  supplierName: (id) => supplierNameFor(suppliers.value, id),
  onError: (message) => toast?.error(message),
})
const {
  showImportDialog, importSupplierId, importFile, importing, importError, importResult,
  handleImportClick, handleFileSelect, handleImportConfirm, closeImportDialog,
} = useProductCsvImport({ importCsv, reloadProducts: load })
const { refreshingImages, handleRefreshImages } = useProductImageRefresh({
  selectedSupplier: computed(() => choices.value.shop || 'all'), refreshProducts: load, toast,
})
</script>

<template>
  <ListPage
    :loading="!answer && !error" loading-label="Loading products…" :error="error" :empty="empty"
    empty-icon="lucide:package-x" empty-title="No products yet"
    empty-description="Start by adding products or scraping suppliers.">
    <template #header>
      <ProductCatalogHeader
        :exporting="exporting" :refreshing-images="refreshingImages" :gone="choices.gone" :read-only="readOnly"
        @import="handleImportClick" @export="exportToCsv" @refresh-images="handleRefreshImages"
        @create="router.push('/products/new')" @toggle-gone="choose({ gone: !choices.gone })" />
    </template>
    <template #toolbar>
      <CatalogueToolbar v-model:typing="typing" :choices="choices" :suppliers="suppliers" @choose="choose" />
    </template>
    <template #error-action>
      <Button variant="outline" @click="load">Try again</Button>
    </template>
    <template v-if="!readOnly" #empty-action>
      <Button @click="router.push('/products/new')">
        <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
        Add First Product
      </Button>
    </template>

    <div class="grid gap-5 lg:grid-cols-[14.5rem_minmax(0,1fr)] lg:items-start lg:gap-7">
      <CatalogueCategories
        class="min-w-0 lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto" :tree="answer?.tree"
        :group="choices.group" :subcategory="choices.subcategory"
        @choose="(group, subcategory) => choose({ group, subcategory, tags: [] })" />

      <section class="min-w-0 space-y-4" :aria-busy="loading">
        <div v-if="choices.gone" class="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-card px-4 py-2.5 text-sm">
          <span>These are the products no shop sells any more.</span>
          <Button variant="outline" size="sm" @click="choose({ gone: false })">Show what the shops sell</Button>
        </div>
        <ProductTagChips
          v-if="showTags" :tags="answer?.tree.tags" :selected="choices.tags" :limit="8" @toggle="toggleTag"
          @clear="choose({ tags: [] })" />
        <div class="flex min-h-9 flex-wrap items-center justify-between gap-2">
          <p class="text-muted-foreground" aria-live="polite" data-testid="catalogue-count">{{ heading }}</p>
          <Button v-if="narrowed" variant="ghost" size="sm" @click="clear">
            <Icon name="lucide:x" class="mr-1.5 h-4 w-4" />
            Show everything
          </Button>
        </div>

        <ListEmptyState
          v-if="nothing" icon="lucide:search-x" title="Nothing found"
          :description="choices.group ? 'Look in all categories, or use fewer words.' : 'Use fewer words, or another name.'">
          <Button v-if="choices.group" variant="outline" @click="choose({ group: '', subcategory: '', tags: [] })">Look in all categories</Button>
          <Button variant="outline" @click="clear">Show everything</Button>
        </ListEmptyState>

        <div :class="{ 'opacity-60 transition-opacity': loading }" class="space-y-6">
          <div v-for="section in sections" :key="section.key" :data-testid="`catalogue-${section.key}`">
            <h2 v-if="section.key === 'named'" class="mb-3 text-lg font-semibold">
              {{ answer?.answers ? 'These only mention it' : 'No product is called that. These mention it.' }}
            </h2>
            <ul class="grid grid-cols-[repeat(auto-fill,minmax(min(100%,17rem),1fr))] gap-4">
              <li v-for="product in section.products" :key="product.product_id ? `p${product.product_id}` : product.id">
                <CatalogueCard
                  :product="product" :gone="choices.gone" :shop-id="Number(choices.shop)"
                  :category="product.subcategory ? subcategoryLabel(labels, product.subcategory) : undefined" />
              </li>
            </ul>
          </div>
        </div>

        <div v-if="moreToShow" class="pt-2 text-center">
          <Button variant="outline" size="lg" :disabled="loading" data-testid="catalogue-more" @click="showMore">
            Show {{ Math.min(CATALOGUE_STEP, moreToShow) }} more
          </Button>
        </div>
        <p v-else-if="(answer?.total ?? 0) > CATALOGUE_MOST" class="pt-2 text-center text-sm text-muted-foreground">
          These are the first {{ CATALOGUE_MOST }}. Choose a category or type a word to see the others.
        </p>
      </section>
    </div>

    <template #dialogs>
      <ProductImportDialog
        v-model:supplier-id="importSupplierId" :open="showImportDialog" :suppliers="suppliers" :file="importFile"
        :importing="importing" :error="importError" :result="importResult" :get-country-flag="getCountryFlag"
        @close="closeImportDialog" @file-select="handleFileSelect" @confirm="handleImportConfirm" />
    </template>
  </ListPage>
</template>
