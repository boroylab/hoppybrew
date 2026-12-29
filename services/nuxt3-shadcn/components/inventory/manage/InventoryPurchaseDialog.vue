<script setup lang="ts">
/**
 * Manage Inventory's Record Purchase dialog; with `correcting`, the same form
 * puts a purchase right that was entered wrong (#274).
 *
 * Extracted from pages/inventory/manage.vue (#66). The open state and the
 * form are the page's (`v-model:open`, `v-model:form`); Record Purchase is an
 * event.
 */
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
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
import type { PurchaseTransactionInput, StockItem, StockTransaction } from '~/composables/useInventoryLedger'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import { isFilled } from '~/lib/numberBox'
import { withIds } from '~/lib/withIds'
import { formatStockQuantity } from '@/composables/inventoryManage'
import { unitChoices } from '@/composables/stockItemEdit'
import { stockAfter } from '@/composables/useStockCorrections'

const props = defineProps<{
  item: StockItem | null
  suppliers: ScrapingSupplier[]
  /** The last press is still being saved. */
  busy?: boolean
  /** The purchase that is corrected; without one a new purchase is recorded. */
  correcting?: StockTransaction | null
}>()

const open = defineModel<boolean>('open', { required: true })
const purchaseForm = defineModel<PurchaseTransactionInput>('form', { required: true })

const emit = defineEmits<{
  save: []
}>()

// A purchase that never had a price (an import's) can stay without one.
const needsPrice = computed(() =>
  !props.correcting || isFilled(props.correcting.original_unit_cost ?? props.correcting.unit_cost))

/** What is in stock once this is saved: a stock count since then stays in it. */
const after = computed(() => {
  if (!props.correcting || !props.item) return null
  const { quantity, unit } = purchaseForm.value
  return stockAfter(props.item, props.correcting, quantity, unit)
})
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle v-if="correcting">Correct purchase</DialogTitle>
        <DialogTitle v-else>Record Purchase</DialogTitle>
        <DialogDescription v-if="correcting">{{ item?.name }}</DialogDescription>
        <DialogDescription v-else>
          Add inventory for {{ item?.name }}
        </DialogDescription>
      </DialogHeader>
      <div class="space-y-4">
        <div class="grid grid-cols-2 gap-4">
          <div>
            <Label>Quantity *</Label>
            <Input v-model.number="purchaseForm.quantity" type="number" min="0" step="any" />
          </div>
          <div>
            <Label>Unit</Label>
            <Select v-model="purchaseForm.unit">
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="unit in unitChoices(purchaseForm.unit)" :key="unit" :value="unit">{{ unit }}</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
        <div>
          <Label>Unit Cost ({{ purchaseForm.currency || 'EUR' }})<template v-if="needsPrice"> *</template></Label>
          <Input v-model.number="purchaseForm.unit_cost" type="number" min="0" step="any" />
        </div>
        <div>
          <Label>Supplier</Label>
          <Select v-model="purchaseForm.supplier_id">
            <SelectTrigger>
              <SelectValue placeholder="Select supplier" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="supplier in withIds(suppliers)" :key="supplier.id" :value="supplier.id">
                {{ supplier.name }}
              </SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div>
          <Label>Lot Number</Label>
          <Input v-model="purchaseForm.lot_number" placeholder="Optional" />
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <Label>Expiry Date</Label>
            <Input v-model="purchaseForm.expiry_date" type="date" />
          </div>
          <div>
            <Label>Purchase Date</Label>
            <Input v-model="purchaseForm.transaction_date" type="date" />
          </div>
        </div>
        <div>
          <Label>Order Reference</Label>
          <Input v-model="purchaseForm.order_reference" placeholder="e.g., ORD-12345" />
        </div>
        <div>
          <Label>Notes</Label>
          <Textarea v-model="purchaseForm.notes" rows="2" />
        </div>
        <template v-if="correcting && item">
          <p v-if="after !== null" class="text-sm" aria-live="polite" data-testid="stock-after">
            Your stock goes from {{ formatStockQuantity(item.current_stock ?? 0, item.default_unit) }}
            to {{ formatStockQuantity(after, item.default_unit) }}.
          </p>
          <p v-if="correcting.order_id" class="text-xs text-muted-foreground">
            The order in Spending keeps its own cost.
          </p>
        </template>
      </div>
      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button :disabled="busy || !purchaseForm.quantity || (needsPrice && !isFilled(purchaseForm.unit_cost))" @click="emit('save')">
          <template v-if="correcting">Save purchase</template>
          <template v-else>Record Purchase</template>
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
