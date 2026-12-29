<script setup lang="ts">
/**
 * One item's transactions, in Manage Inventory's Transaction History dialog
 * (the dialog itself stays in the page: see DialogDesktopWidth.spec.ts).
 *
 * Extracted from pages/inventory/manage.vue (#66).
 */
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Button } from '@/components/ui/button'
import InventoryPurchaseMenu from '@/components/inventory/manage/InventoryPurchaseMenu.vue'
import InventoryTransactionCost from '@/components/inventory/manage/InventoryTransactionCost.vue'
import type { StockTransaction } from '~/composables/useInventoryLedger'
import {
  formatStockDateTime,
  formatStockQuantity,
  TRANSACTION_TYPES,
} from '@/composables/inventoryManage'

defineProps<{
  transactions: StockTransaction[]
  /** There are older ones to ask for. */
  more?: boolean
}>()
defineEmits<{ correct: [transaction: StockTransaction]; remove: [transaction: StockTransaction]; older: [] }>()
</script>

<template>
  <div class="max-h-96 overflow-y-auto">
    <Table class="phone-rows">
      <TableHeader>
        <TableRow>
          <TableHead>Date</TableHead>
          <TableHead>Type</TableHead>
          <TableHead class="text-right">Quantity</TableHead>
          <TableHead class="text-right">Cost</TableHead>
          <TableHead>Details</TableHead>
          <TableHead><span class="sr-only">Actions</span></TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        <TableRow v-for="mv in transactions" :key="mv.id">
          <TableCell class="row-name">{{ formatStockDateTime(mv.transaction_date) }}</TableCell>
          <TableCell>
            <div class="flex items-center gap-2">
              <Icon :name="TRANSACTION_TYPES[mv.transaction_type]?.icon || 'lucide:rotate-ccw-clock'"
                :class="['h-4 w-4', TRANSACTION_TYPES[mv.transaction_type]?.color]" />
              <span :class="TRANSACTION_TYPES[mv.transaction_type]?.color">
                {{ TRANSACTION_TYPES[mv.transaction_type]?.label || mv.transaction_type }}
              </span>
            </div>
          </TableCell>
          <TableCell class="text-right">
            {{ formatStockQuantity(mv.quantity, mv.unit) }}
          </TableCell>
          <TableCell class="text-right">
            <InventoryTransactionCost :transaction="mv" />
          </TableCell>
          <TableCell>
            <div class="text-sm text-muted-foreground">
              <div v-if="mv.supplier_name">Supplier: {{ mv.supplier_name }}</div>
              <div v-if="mv.batch_name">Batch: {{ mv.batch_name }}</div>
              <div v-if="mv.lot_number">Lot: {{ mv.lot_number }}</div>
              <div v-if="mv.notes">{{ mv.notes }}</div>
            </div>
          </TableCell>
          <TableCell class="row-menu text-right">
            <InventoryPurchaseMenu :transaction="mv" @correct="$emit('correct', mv)" @remove="$emit('remove', mv)" />
          </TableCell>
        </TableRow>
      </TableBody>
    </Table>
    <Button v-if="more" variant="outline" size="sm" class="mt-2" @click="$emit('older')">Show older</Button>
  </div>
</template>
