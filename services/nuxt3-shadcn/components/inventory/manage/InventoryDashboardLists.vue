<script setup lang="ts">
import { tx } from '@/lib/translate'
import { plural } from '~/lib/plural'
/**
 * The lists under the figures on Manage Inventory's Dashboard tab: low
 * inventory (with a Purchase button each), expiring soon, recent purchases,
 * and the value per category. Each shows only when it has something.
 *
 * Extracted from pages/inventory/manage.vue (#66).
 */
import { computed, ref } from 'vue'
import { Badge } from '@/components/ui/badge'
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
import type { InventoryDashboard, StockItem } from '~/composables/useInventoryLedger'
import { useStockCurrency, formatStockDate, formatStockQuantity } from '@/composables/inventoryManage'
import { useCurrentUser } from '@/composables/useCurrentUser'

// A viewer may only read: no button that the server would refuse.
const { readOnly } = useCurrentUser()

// In the currency picked for the app, 0 as a price (#538).
const formatCost = useStockCurrency()

const props = defineProps<{
  dashboard: InventoryDashboard | null
}>()

const emit = defineEmits<{
  purchase: [item: StockItem]
}>()

// The first few, and a button for the rest (#440).
const FIRST = 5
const allLow = ref(false)
const allExpiring = ref(false)
const low = computed(() => props.dashboard?.low_stock_items ?? [])
/** What can still be used in time first, the soonest on top; the server starts with the longest expired. */
const expiring = computed(() => {
  const items = props.dashboard?.expiring_soon_items ?? []
  return [...items.filter((item) => !item.is_expired), ...items.filter((item) => item.is_expired)]
})

/** The whole row opens its item; the name is the link for the keyboard (#468). */
const router = useRouter()
const openItem = (id: number) => router.push(`/inventory/items/${id}`)
</script>

<template>
  <!-- Low Inventory Alert -->
  <Card v-if="low.length">
    <CardHeader>
      <CardTitle class="flex items-center gap-2 text-destructive">
        <Icon name="lucide:triangle-alert" class="h-5 w-5" />
        Low Inventory Items
      </CardTitle>
    </CardHeader>
    <CardContent>
      <Table class="phone-rows">
        <TableHeader>
          <TableRow>
            <TableHead>Item</TableHead>
            <TableHead>Category</TableHead>
            <TableHead class="text-right">On Hand</TableHead>
            <TableHead class="text-right">Reorder Point</TableHead>
            <TableHead class="text-right">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="item in allLow ? low : low.slice(0, FIRST)" :key="item.id" class="cursor-pointer" @click="openItem(item.id)">
            <TableCell class="row-name font-medium">
              <NuxtLink :to="`/inventory/items/${item.id}`" class="underline-offset-4 hover:underline" @click.stop>{{ item.name }}</NuxtLink>
            </TableCell>
            <TableCell>
              <Badge variant="outline">{{ tx(item.category) }}</Badge>
            </TableCell>
            <TableCell class="text-right text-destructive font-bold">
              {{ formatStockQuantity(item.current_stock, item.current_stock_unit) }}
            </TableCell>
            <TableCell class="text-right">
              <span class="phone-label">Reorder Point</span>
              {{ formatStockQuantity(item.reorder_point, item.default_unit) }}
            </TableCell>
            <TableCell class="row-menu text-right" @click.stop>
              <Button v-if="!readOnly" size="sm" variant="outline" @click="emit('purchase', item)">
                <Icon name="lucide:plus" class="h-4 w-4 mr-1" />
                Purchase
              </Button>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
      <Button v-if="low.length > FIRST" variant="outline" size="sm" class="mt-2" @click="allLow = !allLow">
        {{ allLow ? tx('Show less') : tx('Show all {0}', [low.length]) }}
      </Button>
    </CardContent>
  </Card>

  <!-- Expiring Soon -->
  <Card v-if="expiring.length">
    <CardHeader>
      <CardTitle class="flex items-center gap-2 text-warn">
        <Icon name="lucide:calendar" class="h-5 w-5" />
        Expiring Soon
      </CardTitle>
    </CardHeader>
    <CardContent>
      <Table class="phone-rows">
        <TableHeader>
          <TableRow>
            <TableHead>Item</TableHead>
            <TableHead>Expiry Date</TableHead>
            <TableHead class="text-right">On Hand</TableHead>
            <TableHead>Location</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="item in allExpiring ? expiring : expiring.slice(0, FIRST)" :key="item.id" class="cursor-pointer" @click="openItem(item.id)">
            <TableCell class="row-name font-medium">
              <NuxtLink :to="`/inventory/items/${item.id}`" class="underline-offset-4 hover:underline" @click.stop>{{ item.name }}</NuxtLink>
            </TableCell>
            <TableCell class="font-medium" :class="item.is_expired ? 'text-destructive' : 'text-warn'">
              {{ formatStockDate(item.nearest_expiry) }}
              <Badge v-if="item.is_expired" variant="destructive" class="ml-1">expired</Badge>
            </TableCell>
            <TableCell class="text-right">
              {{ formatStockQuantity(item.current_stock, item.current_stock_unit) }}
            </TableCell>
            <TableCell :class="{ 'max-sm:hidden': !item.storage_location }">{{ item.storage_location || '–' }}</TableCell>
          </TableRow>
        </TableBody>
      </Table>
      <Button v-if="expiring.length > FIRST" variant="outline" size="sm" class="mt-2" @click="allExpiring = !allExpiring">
        {{ allExpiring ? tx('Show less') : tx('Show all {0}', [expiring.length]) }}
      </Button>
    </CardContent>
  </Card>

  <!-- Recent Purchases -->
  <Card v-if="dashboard?.recent_purchases?.length">
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:rotate-ccw-clock" class="h-5 w-5" />
        Recent Purchases
      </CardTitle>
    </CardHeader>
    <CardContent>
      <Table class="phone-rows">
        <TableHeader>
          <TableRow>
            <TableHead>Date</TableHead>
            <TableHead>Item</TableHead>
            <TableHead class="text-right">Quantity</TableHead>
            <TableHead class="text-right">Cost</TableHead>
            <TableHead>Supplier</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="mv in dashboard.recent_purchases" :key="mv.id" class="cursor-pointer" @click="openItem(mv.stock_item_id)">
            <TableCell>{{ formatStockDate(mv.transaction_date) }}</TableCell>
            <TableCell class="row-name font-medium">
              <NuxtLink :to="`/inventory/items/${mv.stock_item_id}`" class="underline-offset-4 hover:underline" @click.stop>{{ mv.stock_item_name }}</NuxtLink>
            </TableCell>
            <TableCell class="text-right">{{ formatStockQuantity(mv.quantity, mv.unit) }}
            </TableCell>
            <TableCell class="text-right"><InventoryTransactionCost :transaction="mv" /></TableCell>
            <TableCell :class="{ 'max-sm:hidden': !mv.supplier_name }">{{ mv.supplier_name || '–' }}</TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </CardContent>
  </Card>

  <!-- Category Breakdown -->
  <Card v-if="dashboard?.category_breakdown">
    <CardHeader>
      <CardTitle>Inventory by Category</CardTitle>
    </CardHeader>
    <CardContent>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div v-for="(data, category) in dashboard.category_breakdown" :key="category"
          class="p-4 border rounded-lg">
          <div class="text-sm text-muted-foreground capitalize">{{ tx(String(category)) }}</div>
          <div class="text-xl font-bold">{{ plural(data.count, 'item') }}</div>
          <div class="text-sm text-muted-foreground">{{ formatCost(data.value) }}</div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
