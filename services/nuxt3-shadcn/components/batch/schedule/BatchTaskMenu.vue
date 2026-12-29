<script setup lang="ts">
/**
 * The three dots of one task in the Brew Schedule. Three small buttons stood
 * here side by side, and the last one deleted the task at once.
 */
import { ref } from 'vue'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

type Choice = 'add-subtask' | 'edit' | 'remove'
defineProps<{ name: string; withSubtask?: boolean }>()
const emit = defineEmits<{ 'add-subtask': []; edit: []; remove: [] }>()

// Said once the menu has closed and focus is back on the dots, so that a box
// or a dialog it opens keeps the focus, and gives it back to the dots. The menu
// itself would take the focus back a moment later, from that box.
const dots = ref<InstanceType<typeof Button> | null>(null)
let chosen: Choice | null = null
function closed(event: Event) {
  const choice = chosen
  chosen = null
  if (!choice) return
  event.preventDefault()
  setTimeout(() => {
    ;(dots.value?.$el as HTMLElement | undefined)?.focus()
    if (choice === 'add-subtask') emit('add-subtask')
    else if (choice === 'edit') emit('edit')
    else emit('remove')
  })
}
</script>

<template>
  <DropdownMenu>
    <DropdownMenuTrigger as-child>
      <Button ref="dots" :aria-label="`Actions: ${name}`" variant="ghost" size="icon" class="h-7 w-7 shrink-0" data-testid="task-menu">
        <Icon name="mdi:dots-vertical" class="h-5 w-5" />
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end" @close-auto-focus="closed">
      <DropdownMenuItem v-if="withSubtask" data-testid="task-menu-subtask" @select="chosen = 'add-subtask'">
        <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
        Add sub-task
      </DropdownMenuItem>
      <DropdownMenuItem data-testid="task-menu-edit" @select="chosen = 'edit'">
        <Icon name="mdi:pencil" class="mr-2 h-4 w-4" />
        Edit
      </DropdownMenuItem>
      <DropdownMenuSeparator />
      <DropdownMenuItem class="text-destructive focus:text-destructive" data-testid="task-menu-delete" @select="chosen = 'remove'">
        <Icon name="mdi:delete" class="mr-2 h-4 w-4" />
        Delete task
      </DropdownMenuItem>
    </DropdownMenuContent>
  </DropdownMenu>
</template>
