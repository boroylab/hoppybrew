<script setup lang="ts">
/**
 * The filters above Manage Inventory's item list: search, category, "Low
 * inventory only" and the used-up items that were taken off the list.
 *
 * Extracted from pages/inventory/manage.vue (#66). The values are
 * `v-model`s. `change` fires when the category or a checkbox changes; `search` fires on each keystroke in the search box, and the page
 * debounces that one before it reloads the list (#538). Built on the shared
 * list-page toolbar (#122).
 */
import { Checkbox } from '@/components/ui/checkbox'
import ListToolbar from '@/components/list/ListToolbar.vue'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { INVENTORY_CATEGORIES } from '@/composables/inventoryManage'

const searchQuery = defineModel<string>('search', { required: true })
const categoryFilter = defineModel<string>('category', { required: true })
const lowStockOnly = defineModel<boolean>('lowStockOnly', { required: true })
const showRetired = defineModel<boolean>('showRetired', { default: false })

const emit = defineEmits<{
  change: []
  search: []
}>()
</script>

<template>
  <!-- The shared list-page search/filter bar (#122) -->
  <ListToolbar v-model:search="searchQuery" placeholder="Search items..." @update:search="emit('search')">
    <Select v-model="categoryFilter" @update:model-value="emit('change')">
      <SelectTrigger class="w-full sm:w-[180px]" aria-label="Category">
        <SelectValue placeholder="Category" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All Categories</SelectItem>
        <SelectItem v-for="cat in INVENTORY_CATEGORIES" :key="cat.value" :value="cat.value">
          {{ cat.label }}
        </SelectItem>
      </SelectContent>
    </Select>
    <div class="flex items-center gap-2">
      <Checkbox id="low-stock" v-model:checked="lowStockOnly" @update:checked="emit('change')" />
      <Label for="low-stock" class="text-sm font-normal">Low inventory only</Label>
    </div>
    <div class="flex items-center gap-2">
      <Checkbox id="off-the-list" v-model:checked="showRetired" @update:checked="emit('change')" />
      <Label for="off-the-list" class="text-sm font-normal">Show items taken off the list</Label>
    </div>
  </ListToolbar>
</template>
