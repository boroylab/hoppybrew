<script setup lang="ts">
/**
 * What one transaction cost, in the currency picked for the app, with what
 * the shop charged under it when that was another currency (#269).
 */
import { computed } from 'vue'
import type { StockTransaction } from '~/composables/useInventoryLedger'
import { transactionCost } from '@/composables/inventoryManage'
import { useCurrency } from '@/composables/useCurrency'

const props = defineProps<{ transaction: StockTransaction }>()

const { displayCurrency, formatPrice } = useCurrency()
const cost = computed(() => transactionCost(props.transaction, displayCurrency.value, formatPrice))
</script>

<template>
  {{ cost.shown }}
  <div v-if="cost.paid" class="text-xs text-muted-foreground">{{ cost.paid }}</div>
</template>
