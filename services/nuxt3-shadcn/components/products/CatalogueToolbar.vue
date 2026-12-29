<script setup lang="ts">
/**
 * What narrows and orders the list of products (#416): words, a shop, only
 * what has a price or is in stock, and the currency the prices are read in.
 */
import { computed } from 'vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import { Checkbox } from '@/components/ui/checkbox'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { CatalogueChoices, CatalogueSort } from '@/composables/useCatalogue'
import { currencyOptionLabel, SUPPORTED_CURRENCIES, useCurrency } from '@/composables/useCurrency'
import type { ScrapingSupplier } from '@/composables/useSupplierScraper'
import { withIds } from '@/lib/withIds'
import { tx } from '@/lib/translate'

const props = defineProps<{ choices: CatalogueChoices; suppliers: ScrapingSupplier[] }>()
const typing = defineModel<string>('typing', { required: true })
const emit = defineEmits<{ choose: [some: Partial<CatalogueChoices>] }>()

const { displayCurrency, setDisplayCurrency } = useCurrency()

const SORTS: { value: CatalogueSort; label: string }[] = [
  { value: 'shops', label: tx('Most shops first') },
  { value: 'price', label: tx('Lowest price first') },
  { value: 'name', label: tx('Name A–Z') },
]
const shops = computed(() => withIds(props.suppliers).sort((a, b) => a.name.localeCompare(b.name)))
</script>

<template>
  <ListToolbar v-model:search="typing" placeholder="Search in any language: citra, slad, coupler…" search-label="Search products">
    <div class="w-full sm:w-44">
      <Select :model-value="choices.shop || 'all'" @update:model-value="(shop) => emit('choose', { shop: shop === 'all' ? '' : shop })">
        <SelectTrigger aria-label="Shop"><SelectValue placeholder="Shop" /></SelectTrigger>
        <SelectContent>
          <SelectItem value="all">All shops</SelectItem>
          <SelectItem v-for="shop in shops" :key="shop.id" :value="String(shop.id)">{{ shop.name }}</SelectItem>
        </SelectContent>
      </Select>
    </div>
    <div class="w-full sm:w-48">
      <Select :model-value="choices.sort" @update:model-value="(sort) => emit('choose', { sort: sort as CatalogueSort })">
        <SelectTrigger aria-label="Sort by"><SelectValue placeholder="Sort" /></SelectTrigger>
        <SelectContent>
          <SelectItem v-for="one in SORTS" :key="one.value" :value="one.value">{{ one.label }}</SelectItem>
        </SelectContent>
      </Select>
    </div>
    <Checkbox class="px-1" :checked="choices.priced" @update:checked="(priced) => emit('choose', { priced: !!priced })">
      Only with a price
    </Checkbox>
    <Checkbox class="px-1" :checked="choices.inStock" @update:checked="(inStock) => emit('choose', { inStock: !!inStock })">
      Only in stock
    </Checkbox>
    <div class="col-span-2 w-full sm:w-28">
      <Select :model-value="displayCurrency" @update:model-value="setDisplayCurrency">
        <SelectTrigger aria-label="Show prices in"><SelectValue placeholder="Currency" /></SelectTrigger>
        <SelectContent>
          <SelectItem v-for="one in SUPPORTED_CURRENCIES" :key="one.code" :value="one.code">{{ currencyOptionLabel(one) }}</SelectItem>
        </SelectContent>
      </Select>
    </div>
  </ListToolbar>
</template>
