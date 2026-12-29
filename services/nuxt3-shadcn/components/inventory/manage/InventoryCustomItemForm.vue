<script setup lang="ts">
/**
 * The Custom Item tab of Add Inventory Item, and Edit item: name, category, unit, reorder
 * levels, where it is kept, notes.
 *
 * Extracted from pages/inventory/manage.vue (#66). The form is the page's
 * (`v-model:form`); the boxes edit it in place, as before.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import type { CreateStockItem } from '~/composables/useInventoryLedger'
import { INVENTORY_CATEGORIES } from '@/composables/inventoryManage'
import { unitChoices } from '@/composables/stockItemEdit'

defineProps<{
  /** An item a batch used keeps its category: the batch finds it by that. */
  categoryFixed?: boolean
}>()

const newItemForm = defineModel<CreateStockItem>('form', { required: true })
</script>

<template>
  <div class="space-y-4">
    <div>
      <Label>Name *</Label>
      <Input v-model="newItemForm.name" placeholder="e.g., Cascade Hops" />
    </div>
    <div class="grid grid-cols-2 gap-4">
      <div>
        <Label>Category *</Label>
        <Select v-model="newItemForm.category" :disabled="categoryFixed">
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem v-for="cat in INVENTORY_CATEGORIES" :key="cat.value" :value="cat.value">
              {{ cat.label }}
            </SelectItem>
          </SelectContent>
        </Select>
        <p v-if="categoryFixed" class="mt-1 text-xs text-muted-foreground">
          A batch used it, so the category stays.
        </p>
      </div>
      <div>
        <Label>Subcategory</Label>
        <Input v-model="newItemForm.subcategory" placeholder="e.g., Pellet" />
      </div>
    </div>
    <div>
      <Label>Default Unit</Label>
      <Select v-model="newItemForm.default_unit">
        <SelectTrigger>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem v-for="unit in unitChoices(newItemForm.default_unit)" :key="unit" :value="unit">{{ unit }}</SelectItem>
        </SelectContent>
      </Select>
      <slot name="unit" />
    </div>
    <div class="grid grid-cols-2 gap-4">
      <div>
        <Label>Reorder Point</Label>
        <Input v-model.number="newItemForm.reorder_point" type="number" min="0" step="any" />
      </div>
      <div>
        <Label>Reorder Qty</Label>
        <Input v-model.number="newItemForm.reorder_quantity" type="number" min="0" step="any" />
      </div>
    </div>
    <div>
      <Label>Storage Location</Label>
      <Input v-model="newItemForm.storage_location" placeholder="e.g., Freezer" />
    </div>
    <div>
      <Label>Notes</Label>
      <Textarea v-model="newItemForm.notes" rows="2" />
    </div>
  </div>
</template>
