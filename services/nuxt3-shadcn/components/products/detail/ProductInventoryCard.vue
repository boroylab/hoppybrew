<script setup lang="ts">
/**
 * What the brewer has of the product, whichever shop it came from (#416), and
 * when the first of it expires.
 */
import { formatStockQuantity } from '@/composables/inventoryManage'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { StockItem } from '@/composables/useInventoryLedger'
import { formatDate } from '@/lib/dates'

defineProps<{
  items: StockItem[]
  loading: boolean
  error: string | null
  summary: { totals: Array<{ quantity: number; unit: string }>; nearestExpiry: string | null | undefined } | null
}>()
</script>

<template>
  <Card data-testid="product-inventory">
    <CardHeader class="pb-3">
      <CardTitle class="text-xl">In your brewery</CardTitle>
    </CardHeader>
    <CardContent>
      <p v-if="loading && !items.length" class="text-muted-foreground">Loading inventory...</p>
      <Alert v-else-if="error" variant="destructive">
        <Icon name="lucide:alert-circle" class="w-4 h-4" />
        <AlertTitle>Error</AlertTitle>
        <AlertDescription>{{ error }}</AlertDescription>
      </Alert>
      <p v-else-if="items.length === 0" class="text-muted-foreground">
        Nothing in your inventory goes by this name. What you add to the shopping list comes here when it is received.
      </p>
      <template v-else>
        <dl class="divide-y">
          <div class="flex justify-between gap-3 py-2 first:pt-0">
            <dt class="text-muted-foreground">On hand</dt>
            <dd class="font-semibold tabular-nums">{{ summary?.totals.map((one) => formatStockQuantity(one.quantity, one.unit)).join(' + ') || '–' }}</dd>
          </div>
          <div v-if="summary?.nearestExpiry" class="flex justify-between gap-3 py-2">
            <dt class="text-muted-foreground">Nearest expiry</dt>
            <dd class="font-semibold">{{ formatDate(summary.nearestExpiry) }}</dd>
          </div>
        </dl>
        <ul class="divide-y border-t">
          <li v-for="item in items" :key="item.id" class="flex justify-between gap-3 py-2 text-sm">
            <div class="min-w-0">
              <NuxtLink :to="`/inventory/items/${item.id}`" class="break-words text-primary underline-offset-4 hover:underline pointer-coarse:py-2">
                {{ item.name }}
              </NuxtLink>
              <p v-if="items.length > 1 && item.nearest_expiry" class="text-xs text-muted-foreground">Best before {{ formatDate(item.nearest_expiry) }}</p>
            </div>
            <span class="shrink-0 tabular-nums">{{ formatStockQuantity(Number(item.current_stock ?? 0), item.current_stock_unit || item.default_unit || undefined) }}</span>
          </li>
        </ul>
      </template>
    </CardContent>
  </Card>
</template>
