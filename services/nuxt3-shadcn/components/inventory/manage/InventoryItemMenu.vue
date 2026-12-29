<script setup lang="ts">
/**
 * The three dots of one stock item in Manage Inventory: edit it, see its
 * history, take it off the list when it is used up (or put it back), delete it.
 * A viewer sees the history only.
 */
import { onMounted } from 'vue'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import type { StockItem } from '@/composables/useInventoryLedger'
import { isUsedUp } from '@/composables/inventoryManage'
import { useCurrentUser } from '@/composables/useCurrentUser'

defineProps<{ item: StockItem }>()
defineEmits<{ edit: []; history: []; list: [listed: boolean]; delete: [] }>()

const { canWrite, load } = useCurrentUser()
onMounted(() => { load() })
</script>

<template>
  <DropdownMenu>
    <DropdownMenuTrigger as-child>
      <Button :aria-label="`Actions: ${item.name}`" variant="ghost" size="icon" class="h-9 w-9 shrink-0" data-testid="item-menu">
        <Icon name="mdi:dots-vertical" class="h-5 w-5" />
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end">
      <DropdownMenuItem v-if="canWrite" data-testid="item-menu-edit" @click="$emit('edit')">
        <Icon name="lucide:pencil" class="mr-2 h-4 w-4" />
        Edit item
      </DropdownMenuItem>
      <DropdownMenuItem data-testid="item-menu-history" @click="$emit('history')">
        <Icon name="lucide:rotate-ccw-clock" class="mr-2 h-4 w-4" />
        View History
      </DropdownMenuItem>
      <template v-if="canWrite">
        <DropdownMenuItem v-if="item.is_active === false" data-testid="item-menu-list" @click="$emit('list', true)">
          <Icon name="lucide:package" class="mr-2 h-4 w-4" />
          Put back on the list
        </DropdownMenuItem>
        <DropdownMenuItem v-else-if="isUsedUp(item)" data-testid="item-menu-list" @click="$emit('list', false)">
          <Icon name="lucide:archive" class="mr-2 h-4 w-4" />
          Take off the list
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem class="text-destructive focus:text-destructive" data-testid="item-menu-delete" @click="$emit('delete')">
          <Icon name="mdi:delete" class="mr-2 h-4 w-4" />
          Delete item
        </DropdownMenuItem>
      </template>
    </DropdownMenuContent>
  </DropdownMenu>
</template>
