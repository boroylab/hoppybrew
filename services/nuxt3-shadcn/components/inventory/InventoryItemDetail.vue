<script setup lang="ts">
import { formatStockQuantity } from '@/composables/inventoryManage'
import type { StockItem, StockTransaction } from '~/composables/useInventoryLedger'
import { errorMessage } from '~/lib/errors'
import { orderPath, orderSupplierKey } from '~/composables/orderList'
import { shownNumber } from '@/lib/numbers'
import { tx } from '@/lib/translate'
import InventoryEditItemDialog from '@/components/inventory/manage/InventoryEditItemDialog.vue'
import InventoryPurchaseDialog from '@/components/inventory/manage/InventoryPurchaseDialog.vue'
import InventoryPurchaseMenu from '@/components/inventory/manage/InventoryPurchaseMenu.vue'
import type { InventoryToast } from '@/composables/useInventoryItemActions'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { allMovements, HISTORY_PAGE } from '@/composables/stockHistory'
import { useStockCorrections } from '@/composables/useStockCorrections'
import { useSupplierScraper } from '@/composables/useSupplierScraper'

const props = defineProps<{
  itemId: number
  backPath?: string
}>()

const router = useRouter()
const inventoryLedger = useInventoryLedger()
const { formatDate } = useFormatters()

const loading = ref(false)
const error = ref<string | null>(null)
const item = ref<StockItem | null>(null)
/** Every movement: what the brewer looks for may be years back (#441). */
const transactions = ref<StockTransaction[]>([])
const shownRows = ref(20)

// Cross-navigation (issue #128): which batches consumed this item, and which
// orders supplied it — derived from the item's ledger transactions.
const usedInBatches = computed(() => {
  const seen = new Map<number, string>()
  for (const mv of transactions.value) {
    if (mv.batch_id && !seen.has(mv.batch_id)) {
      seen.set(mv.batch_id, mv.batch_name || tx('Batch #{0}', [mv.batch_id]))
    }
  }
  return Array.from(seen, ([id, name]) => ({ id, name }))
})

// An order is its supplier and its reference (#701): the link names both,
// encoded (#715.4). A purchase from a shopping-list row with no reference
// opens that row.
const relatedOrders = computed(() => {
  const seen = new Map<string, { key: string; label: string; path: string }>()
  for (const mv of transactions.value) {
    if (mv.order_reference) {
      const key = `${orderSupplierKey(mv.supplier_id)}\u0000${mv.order_reference}`
      if (!seen.has(key)) {
        seen.set(key, { key, label: mv.order_reference, path: orderPath(mv.order_reference, mv.supplier_id ?? null) })
      }
    } else if (mv.order_id) {
      const key = `row\u0000${mv.order_id}`
      if (!seen.has(key)) {
        seen.set(key, { key, label: tx('Item #{0}', [mv.order_id]), path: `/inventory/shopping-list/${mv.order_id}` })
      }
    }
  }
  return Array.from(seen.values())
})

function normalizeCategory(category?: string): string {
  const c = (category || '').toLowerCase().trim()
  const map: Record<string, string> = {
    hops: 'hop',
    hop: 'hop',
    fermentables: 'fermentable',
    fermentable: 'fermentable',
    malt: 'fermentable',
    malts: 'fermentable',
    yeast: 'yeast',
    yeasts: 'yeast',
    misc: 'misc',
    miscs: 'misc',
    consumables: 'consumable',
    consumable: 'consumable',
  }
  return map[c] || c
}

const resolvedBackPath = computed(() => {
  if (props.backPath) return props.backPath
  const c = normalizeCategory(item.value?.category)
  if (c === 'hop') return '/inventory/hops'
  if (c === 'yeast') return '/inventory/yeasts'
  if (c === 'fermentable') return '/inventory/fermentables'
  if (c === 'misc') return '/inventory/miscs'
  return '/inventory/manage'
})

async function load() {
  if (!Number.isFinite(props.itemId) || props.itemId <= 0) {
    error.value = tx('Invalid inventory item ID')
    item.value = null
    return
  }

  loading.value = true
  error.value = null
  try {
    const found = await inventoryLedger.fetchStockItem(props.itemId)
    transactions.value = await allMovements(inventoryLedger.fetchTransactions, props.itemId)
    item.value = found
  } catch (e) {
    error.value = errorMessage(e, tx('Failed to load inventory item'))
    item.value = null
    transactions.value = []
  } finally {
    loading.value = false
  }
}

function openProductDetails() {
  if (!item.value?.product_id) return
  router.push(`/products/${item.value.product_id}`)
}

function openCatalogSearch() {
  if (!item.value) return
  router.push({
    path: '/products',
    query: { q: item.value.name },
  })
}

// Putting it right (#274): the item and its unit, and a purchase.
const { canWrite, load: loadUser } = useCurrentUser()
const { suppliers, fetchSuppliers } = useSupplierScraper()
const {
  correcting, showEditDialog, editedItem, editForm, openEditDialog, handleSaveItem,
  showCorrectDialog, correctedItem, correctedPurchase, correctForm,
  openCorrectDialog, handleCorrectPurchase, handleRemovePurchase,
} = useStockCorrections({
  inventoryLedger,
  toast: useNuxtApp().$toast as InventoryToast | undefined,
  reload: load,
})
async function correct(bought: StockTransaction) {
  if (!suppliers.value.length) await fetchSuppliers()
  await openCorrectDialog(bought)
}

onMounted(() => { loadUser() })
onMounted(load)
watch(() => props.itemId, () => {
  shownRows.value = 20
  load()
})
</script>

<template>
  <!--
    Phone (#180): the layout already pads the page, so the extra p-8 starts at
    `sm`, and the outer grid is one minmax(0, 1fr) column (`grid-cols-1`) so the
    transactions table scrolls inside its card instead of stretching the whole
    page past the screen edge, where the content pane clips it.
  -->
  <div class="min-h-screen bg-background text-foreground sm:p-8">
    <div class="flex flex-wrap gap-2 items-center justify-between mb-6">
      <div class="min-w-0">
        <h1 class="text-3xl font-bold mb-1">
          {{ item?.name || 'Inventory Item' }}
        </h1>
        <p class="text-muted-foreground">
          {{ tx(item?.category || 'inventory') }}
          <span v-if="item?.subcategory">• {{ item.subcategory }}</span>
          <Badge v-if="item?.is_active === false" variant="secondary" class="ml-2">off the list</Badge>
        </p>
      </div>

      <div class="flex flex-wrap gap-2">
        <Button variant="outline" @click="router.push(resolvedBackPath)">
          Back
        </Button>
        <Button v-if="canWrite && item" variant="outline" @click="openEditDialog(item)">Edit item</Button>
        <Button
          v-if="item?.product_id"
          variant="outline"
          @click="openProductDetails"
        >
          Product Details
        </Button>
        <Button v-else variant="outline" @click="openCatalogSearch">
          Find in Catalog
        </Button>
        <Button @click="router.push('/inventory/manage')">Manage Inventory</Button>
      </div>
    </div>

    <div v-if="loading" class="text-muted-foreground">Loading item…</div>
    <div
      v-else-if="error"
      class="bg-destructive/10 border border-destructive text-destructive px-4 py-3 rounded"
    >
      {{ error }}
    </div>

    <div v-else-if="item" class="grid grid-cols-1 gap-4">
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card>
          <CardHeader class="pb-2">
            <CardTitle class="text-sm font-medium text-muted-foreground">
              On Hand
            </CardTitle>
          </CardHeader>
          <CardContent class="text-2xl font-semibold">
            {{ formatStockQuantity(item.current_stock ?? 0, item.current_stock_unit || item.default_unit) }}
          </CardContent>
        </Card>

        <Card>
          <CardHeader class="pb-2">
            <CardTitle class="text-sm font-medium text-muted-foreground">
              Nearest Expiry
            </CardTitle>
          </CardHeader>
          <CardContent class="text-2xl font-semibold">
            {{ item.nearest_expiry ? formatDate(item.nearest_expiry) : '—' }}
            <Badge v-if="item.is_expired" variant="destructive">expired</Badge>
          </CardContent>
        </Card>

        <Card>
          <CardHeader class="pb-2">
            <CardTitle class="text-sm font-medium text-muted-foreground">
              Storage
            </CardTitle>
          </CardHeader>
          <CardContent class="text-sm">
            <div class="font-medium">
              {{ item.storage_location || '—' }}
            </div>
            <div class="text-muted-foreground">
              {{ item.storage_notes || '—' }}
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Notes</CardTitle>
        </CardHeader>
        <CardContent class="text-sm text-muted-foreground">
          {{ item.notes || '—' }}
        </CardContent>
      </Card>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card>
          <CardHeader class="pb-2">
            <CardTitle class="text-base">Used in Batches</CardTitle>
          </CardHeader>
          <CardContent>
            <div
              v-if="usedInBatches.length === 0"
              class="text-sm text-muted-foreground"
            >
              Not yet used in any batch.
            </div>
            <div v-else class="flex flex-wrap gap-2">
              <Button
                v-for="b in usedInBatches"
                :key="b.id"
                variant="outline"
                size="sm"
                @click="router.push(`/batches/${b.id}`)"
              >
                <Icon name="lucide:flask-conical" class="mr-1 h-4 w-4" />
                {{ b.name }}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader class="pb-2">
            <CardTitle class="text-base">From Orders</CardTitle>
          </CardHeader>
          <CardContent>
            <div
              v-if="relatedOrders.length === 0"
              class="text-sm text-muted-foreground"
            >
              No linked purchase orders.
            </div>
            <div v-else class="flex flex-wrap gap-2">
              <Button
                v-for="o in relatedOrders"
                :key="o.key"
                variant="outline"
                size="sm"
                @click="router.push(o.path)"
              >
                <Icon name="lucide:receipt" class="mr-1 h-4 w-4" />
                {{ o.label }}
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent Transactions</CardTitle>
        </CardHeader>
        <CardContent>
          <div
            v-if="transactions.length === 0"
            class="text-sm text-muted-foreground"
          >
            No transactions recorded.
          </div>
          <Table v-else>
            <TableHeader>
              <TableRow>
                <TableHead>Date</TableHead>
                <TableHead>Type</TableHead>
                <TableHead class="text-right">Qty</TableHead>
                <TableHead>Unit</TableHead>
                <TableHead>Lot</TableHead>
                <TableHead>Expiry</TableHead>
                <TableHead><span class="sr-only">Actions</span></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-for="mv in transactions.slice(0, shownRows)" :key="mv.id">
                <TableCell>
                  {{ mv.transaction_date ? formatDate(mv.transaction_date) : '—' }}
                </TableCell>
                <TableCell>{{ mv.transaction_type }}</TableCell>
                <TableCell class="text-right">{{ shownNumber(mv.quantity) }}</TableCell>
                <TableCell>{{ mv.unit }}</TableCell>
                <TableCell>{{ mv.lot_number || '—' }}</TableCell>
                <TableCell>
                  {{ mv.expiry_date ? formatDate(mv.expiry_date) : '—' }}
                </TableCell>
                <TableCell class="text-right">
                  <InventoryPurchaseMenu :transaction="mv" @correct="correct(mv)" @remove="handleRemovePurchase(mv)" />
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
          <Button v-if="transactions.length > shownRows" variant="outline" size="sm" class="mt-2" @click="shownRows += HISTORY_PAGE">
            Show older
          </Button>
        </CardContent>
      </Card>
    </div>

    <InventoryEditItemDialog
      v-if="editedItem && editForm"
      v-model:open="showEditDialog" v-model:form="editForm" :item="editedItem" :busy="correcting"
      @save="handleSaveItem"
    />
    <InventoryPurchaseDialog
      v-model:open="showCorrectDialog" v-model:form="correctForm" :item="correctedItem"
      :suppliers="suppliers" :correcting="correctedPurchase" :busy="correcting"
      @save="handleCorrectPurchase"
    />
  </div>
</template>
