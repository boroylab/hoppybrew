<script setup lang="ts">
/**
 * The Products page's title, "Add Product", and the rest of what can be done
 * with the catalogue in one menu that is always there (#416). Presentational:
 * each entry is an emit, and the page does the work.
 */
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import ListPageHeader from '@/components/list/ListPageHeader.vue'

defineProps<{
  exporting: boolean
  refreshingImages: boolean
  /** The list shows what no shop sells any more. */
  gone: boolean
  /** A viewer only looks and exports: the API refuses the rest (#767). */
  readOnly?: boolean
}>()
const emit = defineEmits<{ import: []; export: []; 'refresh-images': []; create: []; 'toggle-gone': [] }>()
</script>

<template>
  <ListPageHeader title="Products" icon="lucide:tags" description="Every shop you buy from, in one list.">
    <template #actions>
      <Button v-if="!readOnly" @click="emit('create')">
        <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
        Add Product
      </Button>
      <DropdownMenu>
        <DropdownMenuTrigger as-child>
          <Button variant="outline" size="icon" aria-label="More product actions" data-testid="catalogue-menu">
            <Icon name="mdi:dots-vertical" class="h-5 w-5" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem v-if="!readOnly" @select="emit('import')">
            <Icon name="lucide:upload" class="mr-2 h-4 w-4" />
            Import products from a file
          </DropdownMenuItem>
          <DropdownMenuItem :disabled="exporting" @select="emit('export')">
            <Icon name="lucide:download" class="mr-2 h-4 w-4" />
            Export this list to a file
          </DropdownMenuItem>
          <DropdownMenuItem v-if="!readOnly" :disabled="refreshingImages" @select="emit('refresh-images')">
            <Icon name="lucide:image" class="mr-2 h-4 w-4" />
            Load missing pictures
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem data-testid="catalogue-gone" @select="emit('toggle-gone')">
            <Icon :name="gone ? 'lucide:store' : 'lucide:archive'" class="mr-2 h-4 w-4" />
            {{ gone ? 'Show what the shops sell' : 'Show products no longer sold' }}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </template>
  </ListPageHeader>
</template>
