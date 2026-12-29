<script setup lang="ts">
/**
 * The top of a product's page (#416): its picture, name and makers, the
 * lowest price of all shops and which shop asks it, and what can be done.
 * Until the prices are there it shows the listing that was opened.
 *
 * `ready` is false until the product has loaded: adding and deleting need it
 * (#591). Reading the shop's page again is only ever asked for from here
 * (#681).
 */
import { computed } from 'vue'
import CataloguePicture from '@/components/products/CataloguePicture.vue'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useCataloguePrice } from '@/composables/useCataloguePrice'
import { useCurrentUser } from '@/composables/useCurrentUser'
import type { CatalogueProduct } from '@/composables/useSupplierProducts'
import type { SupplierProduct } from '@/composables/useSupplierScraper'
import { packText } from '@/lib/cataloguePrice'
import { productWord } from '@/lib/productWords'
import { tx } from '@/lib/translate'

const props = defineProps<{
  product: SupplierProduct | null
  catalogue: CatalogueProduct | null
  ready: boolean
  refreshing?: boolean
}>()
const emit = defineEmits<{ back: []; 'add-to-list': []; 'refresh-details': []; edit: []; delete: [] }>()

// A viewer may only read: no button that the server would refuse.
const { readOnly } = useCurrentUser()
const { compared, asked } = useCataloguePrice()

const title = computed(() => props.catalogue?.title ?? props.product?.name ?? '')
const under = computed(() => {
  const one = props.catalogue
  if (!one) return props.product?.manufacturer ?? ''
  const makers = one.makers.length > 4 ? tx('{0} and others', [one.makers.slice(0, 4).join(', ')]) : one.makers.join(', ')
  return [one.category && productWord(one.category), makers].filter(Boolean).join(' · ')
})
const lowest = computed(() => props.catalogue?.lowest ?? null)
const price = computed(() => (lowest.value ? compared(lowest.value) : null))
/** "at Shop, 500 g for €18.00" */
const where = computed(() => {
  const one = lowest.value
  if (!one) return ''
  const pack = packText(one.pack)
  return pack && one.per
    ? tx('at {0}, {1} for {2}', [one.shop, pack, asked(one).display])
    : tx('at {0}##shop', [one.shop])
})
</script>

<template>
  <header class="space-y-3">
    <Button variant="ghost" class="-ml-3" @click="emit('back')">
      <Icon name="lucide:arrow-left" class="mr-2 h-4 w-4" />
      Back to the products
    </Button>
    <div
      v-if="product"
      class="grid grid-cols-[92px_minmax(0,1fr)] items-center gap-x-4 gap-y-4 rounded-xl border bg-card p-4 text-card-foreground sm:grid-cols-[130px_minmax(0,1fr)] sm:gap-x-6 sm:p-6 lg:grid-cols-[190px_minmax(0,1fr)_auto]">
      <CataloguePicture
        :picture="catalogue?.picture ?? { ...product, id: product.id ?? null }" :subcategory="catalogue?.subcategory"
        class="h-[92px] w-[92px] self-start sm:h-[130px] sm:w-[130px] lg:h-[190px] lg:w-[190px]" />
      <div class="min-w-0">
        <h1 class="break-words text-2xl font-bold leading-tight sm:text-3xl lg:text-4xl">{{ title }}</h1>
        <p v-if="under" class="mt-1 text-muted-foreground">{{ under }}</p>
        <div v-if="catalogue" class="mt-3" data-testid="lowest-price">
          <p v-if="price" class="flex flex-wrap items-baseline gap-x-2 text-lg">
            <span class="text-2xl font-bold tabular-nums sm:text-3xl">{{ price.amount }}</span>
            <span v-if="price.per">{{ price.per }}</span>
          </p>
          <p v-else>No shop shows a price</p>
          <p v-if="where" class="text-muted-foreground">{{ where }}</p>
          <p v-if="catalogue.gone" class="text-warn">The shops no longer sell it</p>
          <p v-else-if="lowest && !lowest.in_stock" class="text-warn">Not in stock</p>
        </div>
      </div>
      <div v-if="!readOnly" class="col-span-2 flex flex-col gap-2 sm:flex-row lg:col-span-1 lg:w-56 lg:flex-col">
        <Button class="sm:flex-1 lg:flex-none" :disabled="!ready" @click="emit('add-to-list')">
          <Icon name="lucide:shopping-cart" class="mr-2 h-4 w-4" />
          Add to Shopping List
        </Button>
        <div class="flex gap-2 sm:flex-1 lg:flex-none">
          <Button variant="outline" class="flex-1" :disabled="!ready" @click="emit('edit')">
            <Icon name="lucide:pencil" class="mr-2 h-4 w-4" />
            Edit Product
          </Button>
          <DropdownMenu>
            <DropdownMenuTrigger as-child>
              <Button variant="outline" size="icon" :disabled="!ready" aria-label="More product actions" data-testid="product-menu">
                <Icon :name="refreshing ? 'lucide:loader-2' : 'mdi:dots-vertical'" class="h-5 w-5" :class="{ 'animate-spin': refreshing }" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem :disabled="refreshing" data-testid="product-refresh" @select="emit('refresh-details')">
                <Icon name="lucide:refresh-cw" class="mr-2 h-4 w-4" />
                Read the shop’s page again
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem class="text-destructive" data-testid="product-delete" @select="emit('delete')">
                <Icon name="lucide:trash-2" class="mr-2 h-4 w-4" />
                Delete product
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </div>
  </header>
</template>
