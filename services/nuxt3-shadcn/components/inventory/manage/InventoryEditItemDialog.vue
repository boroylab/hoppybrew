<script setup lang="ts">
/**
 * Edit a stock item (#274). A new unit converts what is there; when the two
 * units have no conversion (g to pcs) the dialog asks how many one is.
 */
import { computed, watch } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import InventoryCustomItemForm from '@/components/inventory/manage/InventoryCustomItemForm.vue'
import type { StockItem } from '@/composables/useInventoryLedger'
import {
  asksForFactor, followUnit, unitChangeSays, unitSize, type StockItemForm,
} from '@/composables/stockItemEdit'

const props = defineProps<{ item: StockItem; busy?: boolean }>()
const open = defineModel<boolean>('open', { required: true })
const form = defineModel<StockItemForm>('form', { required: true })
const emit = defineEmits<{ save: [] }>()

const asks = computed(() => asksForFactor(props.item, form.value))
const size = computed(() => unitSize(props.item, form.value))
const says = computed(() => unitChangeSays(props.item, form.value))
// The reorder boxes show the unit chosen, until the brewer types in them.
watch(size, (now, before) => followUnit(props.item, form.value, before))

const ready = computed(() => !!form.value.name.trim() && (!asks.value || size.value !== null))
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Edit item</DialogTitle>
        <DialogDescription>{{ item.name }}</DialogDescription>
      </DialogHeader>
      <InventoryCustomItemForm v-model:form="form" :category-fixed="!!item.last_usage_date">
        <template #unit>
          <div v-if="asks" class="mt-3 space-y-1">
            <Label for="unit-factor">How many {{ form.default_unit }} is one {{ item.default_unit }}? *</Label>
            <Input id="unit-factor" v-model.number="form.unit_factor" type="number" min="0" step="any" />
            <p class="text-xs text-muted-foreground">
              Type 1 if the amounts are right and only the unit was wrong.
            </p>
          </div>
          <p v-if="says" class="mt-2 text-sm" aria-live="polite" data-testid="unit-change">{{ says }}</p>
        </template>
      </InventoryCustomItemForm>
      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button :disabled="busy || !ready" @click="emit('save')">Save item</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
