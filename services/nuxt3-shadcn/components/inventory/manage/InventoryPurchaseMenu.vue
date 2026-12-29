<script setup lang="ts">
/**
 * The three dots of a purchase in an item's history (#274): correct it, or
 * take it out. Nothing for the other kinds of row, and nothing for a viewer.
 */
import { onMounted } from 'vue'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { formatStockDate, formatStockQuantity } from '@/composables/inventoryManage'
import type { StockTransaction } from '@/composables/useInventoryLedger'
import { useCurrentUser } from '@/composables/useCurrentUser'

defineProps<{ transaction: StockTransaction }>()
defineEmits<{ correct: []; remove: [] }>()

const { canWrite, load } = useCurrentUser()
onMounted(() => { load() })
</script>

<template>
  <DropdownMenu v-if="canWrite && transaction.transaction_type === 'purchase'">
    <DropdownMenuTrigger as-child>
      <Button
        :aria-label="`Actions: ${formatStockQuantity(transaction.quantity, transaction.unit)}, ${formatStockDate(transaction.transaction_date)}`"
        variant="ghost" size="icon" class="h-9 w-9 shrink-0" data-testid="purchase-menu"
      >
        <Icon name="mdi:dots-vertical" class="h-5 w-5" />
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end">
      <DropdownMenuItem data-testid="purchase-menu-correct" @click="$emit('correct')">
        <Icon name="lucide:pencil" class="mr-2 h-4 w-4" />
        Correct purchase
      </DropdownMenuItem>
      <DropdownMenuItem class="text-destructive focus:text-destructive" data-testid="purchase-menu-remove" @click="$emit('remove')">
        <Icon name="mdi:delete" class="mr-2 h-4 w-4" />
        Remove purchase
      </DropdownMenuItem>
    </DropdownMenuContent>
  </DropdownMenu>
</template>
