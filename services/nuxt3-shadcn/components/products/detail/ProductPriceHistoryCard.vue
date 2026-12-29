<script setup lang="ts">
/**
 * The product view's "Price History": each recorded price, newest first,
 * with the change from the one before. Prices in two currencies have no
 * difference to show.
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatProductDate, type PriceRecord } from '@/composables/productDetail'
import { useCurrency } from '@/composables/useCurrency'

const props = defineProps<{ priceHistory: PriceRecord[] }>()

const { formatPrice } = useCurrency()

const change = (index: number): string => {
  const now = props.priceHistory[index]
  const before = props.priceHistory[index + 1]
  if (!now || !before || now.currency !== before.currency) return ''
  const difference = now.price - before.price
  return `${difference > 0 ? '+' : ''}${formatPrice(difference, now.currency, false)}`
}
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <CardTitle class="text-xl">Price History</CardTitle>
    </CardHeader>
    <CardContent>
      <p v-if="priceHistory.length === 0" class="text-muted-foreground">
        Only one price has been read so far. Changes are kept here.
      </p>
      <div v-else class="space-y-2">
        <div
          v-for="(record, index) in priceHistory" :key="index"
          class="flex items-center justify-between py-3 border-b last:border-0">
          <div class="flex items-center gap-3">
            <div class="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center">
              <Icon name="lucide:tag" class="w-4 h-4 text-primary" />
            </div>
            <div>
              <span class="text-sm text-muted-foreground">{{ formatProductDate(record.recorded_at)
                }}</span>
              <div v-if="change(index)" class="text-xs text-muted-foreground">{{ change(index) }}</div>
            </div>
          </div>
          <div class="text-lg font-bold">
            {{ formatPrice(record.price, record.currency, false) }}
          </div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
