<script setup lang="ts">
/**
 * What an import of a price list did: new, updated, and the rows it could not
 * read. The server sends the first ten of those and how many there were.
 */
import { computed } from 'vue'
import { plural } from '~/lib/plural'
import { fromServer } from '~/lib/translateServer'
import type { SupplierImportResult } from '@/composables/useSupplierCsvImport'

const props = defineProps<{ result: SupplierImportResult }>()
const shown = computed(() => props.result.errors.slice(0, 5))
const total = computed(() => Math.max(props.result.total_errors ?? 0, props.result.errors.length))
</script>

<template>
  <div class="space-y-2">
    <div class="flex items-center gap-2 text-good">
      <Icon name="lucide:check-circle" class="w-5 h-5" />
      <span>Import completed!</span>
    </div>
    <div class="grid grid-cols-2 gap-2 text-sm">
      <div class="bg-good/15 p-2 rounded">
        <span class="font-medium">{{ result.imported }}</span> new products
      </div>
      <div class="bg-neutral/15 p-2 rounded">
        <span class="font-medium">{{ result.updated }}</span> updated
      </div>
    </div>
    <div v-if="total > 0" class="mt-2">
      <p class="text-sm text-destructive font-medium">{{ plural(total, 'error') }}:</p>
      <ul class="text-xs text-muted-foreground mt-1 space-y-1">
        <li v-for="err in shown" :key="err">{{ fromServer(err) }}</li>
        <li v-if="total > shown.length">... and {{ total - shown.length }} more</li>
      </ul>
    </div>
  </div>
</template>
