<script setup lang="ts">
/**
 * Folded under the prices (#416): what each shop calls the product. This is
 * where a listing that is something else is taken out, and put back.
 */
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import type { CatalogueListing, CatalogueProduct } from '@/composables/useSupplierProducts'
import { safeExternalUrl } from '@/lib/safeUrl'

defineProps<{ catalogue: CatalogueProduct; readOnly?: boolean }>()
const emit = defineEmits<{
  list: [listing: CatalogueListing]
  apart: [listing: CatalogueListing, apart: boolean]
}>()
</script>

<template>
  <div>
    <div
      v-if="catalogue.apart" class="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border px-4 py-2.5 text-sm"
      data-testid="product-apart">
      <span>You said this is not the same as what the other shops sell.</span>
      <Button
        v-if="!readOnly" variant="outline" size="sm"
        @click="emit('apart', catalogue.listings.find((one) => one.listing_id === catalogue.listing_id)!, false)">
        Put it back with the others
      </Button>
    </div>
    <details class="mt-3 border-t pt-2" data-testid="product-names">
      <summary class="flex min-h-11 cursor-pointer items-center gap-2 font-semibold">
        <Icon name="lucide:chevron-right" class="h-4 w-4 transition-transform [details[open]>summary>&]:rotate-90" aria-hidden="true" />
        The names the shops use
      </summary>
      <ul class="divide-y">
        <li v-for="one in catalogue.listings" :key="one.listing_id" class="flex items-center gap-3 py-1.5">
          <div class="min-w-0 flex-1 text-sm">
            <p class="break-words">{{ one.name }}</p>
            <p class="text-muted-foreground">
              {{ one.shop }}<template v-if="one.listing_id === catalogue.listing_id"> · shown below</template>
            </p>
          </div>
          <DropdownMenu>
            <DropdownMenuTrigger as-child>
              <Button variant="ghost" size="icon" :aria-label="`Actions: ${one.name}`" data-testid="listing-menu">
                <Icon name="mdi:dots-vertical" class="h-5 w-5" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem v-if="one.listing_id !== catalogue.listing_id" as-child>
                <NuxtLink :to="`/products/${one.listing_id}`">
                  <Icon name="lucide:info" class="mr-2 h-4 w-4" />
                  Show this shop’s details
                </NuxtLink>
              </DropdownMenuItem>
              <DropdownMenuItem v-if="safeExternalUrl(one.url)" as-child>
                <a :href="safeExternalUrl(one.url)" target="_blank" rel="noopener noreferrer">
                  <Icon name="lucide:external-link" class="mr-2 h-4 w-4" />
                  Open in the shop
                </a>
              </DropdownMenuItem>
              <template v-if="!readOnly">
                <DropdownMenuItem data-testid="listing-list" @select="emit('list', one)">
                  <Icon name="lucide:shopping-cart" class="mr-2 h-4 w-4" />
                  Add to Shopping List
                </DropdownMenuItem>
                <DropdownMenuItem v-if="catalogue.listings.length > 1" data-testid="listing-apart" @select="emit('apart', one, true)">
                  <Icon name="lucide:split" class="mr-2 h-4 w-4" />
                  Not the same: show it on its own
                </DropdownMenuItem>
              </template>
            </DropdownMenuContent>
          </DropdownMenu>
        </li>
      </ul>
    </details>
  </div>
</template>
