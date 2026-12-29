<script setup lang="ts">
/**
 * A table heading that sorts by its column: a button, so that the keyboard
 * reaches it, and the direction is told to a screen reader too (#469).
 */
import { computed } from 'vue'
import { TableHead } from '@/components/ui/table'

const props = defineProps<{
  /** The direction, while the table is sorted by this column. */
  sorted?: 'asc' | 'desc' | null
}>()
defineEmits<{ sort: [] }>()

const ariaSort = computed(() => ({ asc: 'ascending', desc: 'descending' } as const)[props.sorted ?? ''] ?? 'none')
</script>

<template>
  <!-- The button's press arrives here too. -->
  <TableHead class="cursor-pointer" :aria-sort="ariaSort" @click="$emit('sort')">
    <button
      type="button"
      class="inline-flex items-center gap-1 rounded-sm font-medium hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
      <slot />
      <Icon v-if="sorted" :name="sorted === 'asc' ? 'lucide:chevron-up' : 'lucide:chevron-down'" class="h-4 w-4" aria-hidden="true" />
    </button>
  </TableHead>
</template>
