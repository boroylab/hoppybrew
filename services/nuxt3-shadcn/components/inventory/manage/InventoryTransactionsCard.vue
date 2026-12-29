<script setup lang="ts">
/**
 * Manage Inventory's History tab: the latest transactions across every item,
 * loaded when the tab opens (#538), and a Refresh button that loads them again.
 *
 * Extracted from pages/inventory/manage.vue (#66).
 */
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import InventoryTransactionCost from '@/components/inventory/manage/InventoryTransactionCost.vue'
import type { StockTransaction } from '~/composables/useInventoryLedger'
import {
  formatStockDateTime,
  formatStockQuantity,
  TRANSACTION_TYPES,
} from '@/composables/inventoryManage'

defineProps<{
  transactions: StockTransaction[]
  /** Why the list could not be loaded, if it could not. */
  error?: string | null
  /** There are older ones to ask for. */
  more?: boolean
}>()

const router = useRouter()

const emit = defineEmits<{
  refresh: []
  older: []
}>()
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Recent Transactions</CardTitle>
    </CardHeader>
    <CardContent>
      <div class="mb-4">
        <Button variant="outline" @click="emit('refresh')">
          <Icon name="lucide:refresh-cw" class="w-4 h-4 mr-2" />
          Refresh
        </Button>
      </div>
      <p v-if="error" class="mb-4 text-sm text-destructive" role="alert">{{ error }}</p>
      <Table class="phone-rows">
        <TableHeader>
          <TableRow>
            <TableHead>Date</TableHead>
            <TableHead>Type</TableHead>
            <TableHead>Item</TableHead>
            <TableHead class="text-right">Quantity</TableHead>
            <TableHead class="text-right">Cost</TableHead>
            <TableHead>Details</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow
            v-for="mv in transactions" :key="mv.id" class="cursor-pointer"
            @click="router.push(`/inventory/items/${mv.stock_item_id}`)">
            <TableCell>{{ formatStockDateTime(mv.transaction_date) }}</TableCell>
            <TableCell>
              <div class="flex items-center gap-2">
                <Icon :name="TRANSACTION_TYPES[mv.transaction_type]?.icon || 'lucide:rotate-ccw-clock'"
                  :class="['h-4 w-4', TRANSACTION_TYPES[mv.transaction_type]?.color]" />
                <span :class="TRANSACTION_TYPES[mv.transaction_type]?.color">
                  {{ TRANSACTION_TYPES[mv.transaction_type]?.label ||
                  mv.transaction_type }}
                </span>
              </div>
            </TableCell>
            <TableCell class="row-name font-medium">
              <NuxtLink :to="`/inventory/items/${mv.stock_item_id}`" class="underline-offset-4 hover:underline" @click.stop>{{ mv.stock_item_name }}</NuxtLink>
            </TableCell>
            <TableCell class="text-right">
              {{ formatStockQuantity(mv.quantity, mv.unit) }}
            </TableCell>
            <TableCell class="text-right">
              <InventoryTransactionCost :transaction="mv" />
            </TableCell>
            <TableCell>
              <div class="text-sm text-muted-foreground">
                <span v-if="mv.supplier_name">{{ mv.supplier_name }}</span>
                <span v-if="mv.batch_name">Batch: {{ mv.batch_name }}</span>
                <span v-if="mv.lot_number">Lot: {{ mv.lot_number }}</span>
              </div>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
      <Button v-if="more" variant="outline" size="sm" class="mt-2" @click="emit('older')">Show older</Button>
    </CardContent>
  </Card>
</template>
