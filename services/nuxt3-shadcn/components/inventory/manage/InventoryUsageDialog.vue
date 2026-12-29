<script setup lang="ts">
/**
 * Manage Inventory's Record Usage dialog.
 *
 * Extracted from pages/inventory/manage.vue (#66). The open state and the
 * form are the page's (`v-model:open`, `v-model:form`); Record Usage is an
 * event. The batches to choose from are fetched when it opens (#462).
 */
import { computed, watch } from 'vue'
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
import type { StockItem, UsageTransactionInput } from '~/composables/useInventoryLedger'
import { formatStockQuantity, INVENTORY_UNITS } from '@/composables/inventoryManage'
import { useBatches } from '@/composables/useBatches'
import { batchChoices } from '@/composables/useBatchLabel'

defineProps<{
  item: StockItem | null
  /** The last press is still being saved. */
  busy?: boolean
}>()

const open = defineModel<boolean>('open', { required: true })
const usageForm = defineModel<UsageTransactionInput>('form', { required: true })

const emit = defineEmits<{
  save: []
}>()

const { batches, fetchAll } = useBatches()
const choices = computed(() => batchChoices(batches.value))
watch(open, (isOpen) => (isOpen ? fetchAll() : undefined), { immediate: true })

const chosenBatch = computed({
  get: () => usageForm.value.batch_id || 'none',
  set: (id) => { usageForm.value.batch_id = id === 'none' ? undefined : id },
})
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Record Usage</DialogTitle>
        <DialogDescription>
          Record usage of {{ item?.name }}
        </DialogDescription>
      </DialogHeader>
      <div class="space-y-4">
        <div class="p-3 bg-muted rounded-lg">
          <div class="text-sm text-muted-foreground">On Hand</div>
          <div class="text-lg font-bold">
            {{ formatStockQuantity(item?.current_stock, item?.current_stock_unit) }}
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <Label>Quantity Used *</Label>
            <Input v-model.number="usageForm.quantity" type="number" min="0" step="any" />
          </div>
          <div>
            <Label>Unit</Label>
            <Select v-model="usageForm.unit">
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="unit in INVENTORY_UNITS" :key="unit" :value="unit">{{ unit }}</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
        <div>
          <Label for="usage-batch">Used for batch (optional)</Label>
          <Select v-model="chosenBatch">
            <SelectTrigger id="usage-batch">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">No batch</SelectItem>
              <SelectItem v-for="batch in choices" :key="batch.id" :value="batch.id">{{ batch.label }}</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div>
          <Label>Lot Number (optional)</Label>
          <Input v-model="usageForm.lot_number" placeholder="From specific lot" />
        </div>
        <div>
          <Label>Notes</Label>
          <Textarea v-model="usageForm.notes" rows="2" />
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button :disabled="busy || !usageForm.quantity" @click="emit('save')">
          Record Usage
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
