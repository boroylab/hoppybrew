<script setup lang="ts">
/**
 * The batch page's Brew Schedule card: the task list with its sub-tasks,
 * "Add the usual tasks", and the boxes that add a task or a sub-task. Extracted from
 * pages/batches/[id]/index.vue (#66); the tasks, the titles being typed and
 * the requests are in useBatchTasks on the page. What the card counts and
 * lists is derived from the tasks it is given.
 */
import { computed, nextTick, ref } from 'vue'
import { Icon } from '#components'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import BatchTaskMenu from '@/components/batch/schedule/BatchTaskMenu.vue'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  batchCompletedTaskCount,
  batchMilestoneColor,
  batchMilestoneIcon,
  batchMilestoneLabel,
  batchSubtasksOf,
  batchTaskDayLabel,
  batchTopLevelTasks,
} from '@/composables/batchSchedule'
import type { BatchTask } from '@/composables/useBatches'
import { tx } from '@/lib/translate'

/** The title being typed for a new task. */
const newTaskTitle = defineModel<string>('newTaskTitle', { required: true })
/** The title being typed for a new sub-task. */
const newSubtaskTitle = defineModel<string>('newSubtaskTitle', { required: true })
/** The task whose "add sub-task" box is open, if any. */
const addingSubtaskFor = defineModel<number | null>('addingSubtaskFor', { required: true })
const props = defineProps<{
  /** Every task of the batch, sub-tasks included. */
  tasks: BatchTask[]
  tasksLoading: boolean
  seeding: boolean
  /** How many of the usual tasks are not on the list: none, and the button goes. */
  usualTasksLeft: number
  addingTask: boolean
  /** The task a save is in flight for, if any. */
  taskSavingId: number | null
  /** A viewer: the schedule is shown, with nothing to tick, add or change (#628). */
  readOnly?: boolean
}>()
const emit = defineEmits<{
  seed: []
  toggle: [task: BatchTask]
  edit: [task: BatchTask]
  remove: [task: BatchTask]
  'add-task': []
  'add-subtask': [parent: BatchTask]
}>()

const completedCount   = computed(() => batchCompletedTaskCount(props.tasks))
const totalCount       = computed(() => batchTopLevelTasks(props.tasks).length)
const topLevelTasks    = computed(() => batchTopLevelTasks(props.tasks))
const subtasksOf       = (parentId: number) => batchSubtasksOf(props.tasks, parentId)

const confirmDialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
async function remove(task: BatchTask) {
  const sure = await confirmDialog.value?.ask({
    title: tx('Delete this task?'),
    description: [
      tx('"{0}" is deleted. This cannot be undone.', [tx(task.title)]),
      subtasksOf(task.id).length ? tx('Its sub-tasks are deleted too.') : '',
    ].join(' ').trim(),
    confirmLabel: tx('Delete task'),
  })
  if (sure) emit('remove', task)
}

const subtaskBox = ref<HTMLInputElement[]>([])
async function openSubtask(task: BatchTask) {
  addingSubtaskFor.value = task.id
  newSubtaskTitle.value = ''
  await nextTick()
  subtaskBox.value[0]?.focus()
}
</script>

<template>
  <Card class="border-primary">
    <CardHeader class="pb-3 border-b border-border">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <CardTitle class="flex items-center gap-2">
          <Icon name="mdi:checkbox-marked-circle-outline" class="h-5 w-5 shrink-0 text-primary" />
          Brew Schedule
          <span v-if="totalCount > 0" class="text-sm font-normal text-muted-foreground">
            {{ completedCount }}/{{ totalCount }} done
          </span>
        </CardTitle>
        <Button
          v-if="!readOnly && !tasksLoading && usualTasksLeft" size="sm" :variant="topLevelTasks.length ? 'ghost' : 'outline'"
          :disabled="seeding" @click="emit('seed')">
          <Icon name="lucide:zap" class="w-4 h-4 mr-1.5" />{{ seeding ? 'Adding…' : 'Add the usual tasks' }}
        </Button>
      </div>
    </CardHeader>
    <CardContent class="pt-0">
      <div v-if="tasksLoading" class="flex justify-center py-4">
        <Icon name="lucide:loader-circle" class="w-5 h-5 animate-spin text-muted-foreground" />
      </div>
      <div v-else-if="topLevelTasks.length === 0" class="text-sm text-muted-foreground text-center py-4">
        <template v-if="readOnly">No tasks yet.</template>
        <template v-else>No tasks yet. Add the usual ones, or write your own below.</template>
      </div>
      <div v-else class="space-y-0.5 mb-3">
        <template v-for="task in topLevelTasks" :key="task.id">
          <!-- ── Parent task row ── -->
          <div
            data-testid="schedule-task-row" class="flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-muted/40 transition-colors"
            :class="task.completed_at ? 'opacity-60' : ''"
          >
            <button :aria-label="`Done: ${tx(task.title)}`" :aria-pressed="!!task.completed_at" :disabled="readOnly" class="flex flex-shrink-0 items-center justify-center pointer-coarse:min-h-10 pointer-coarse:min-w-10" @click="emit('toggle', task)">
              <Icon v-if="task.completed_at" name="lucide:circle-check" class="w-5 h-5 text-good" />
              <Icon v-else name="lucide:circle" class="w-5 h-5 text-muted-foreground/50 hover:text-primary" />
            </button>
            <button
              class="flex-1 min-w-0 truncate text-sm text-left font-medium pointer-coarse:min-h-10"
              :class="task.completed_at ? 'line-through text-muted-foreground' : ''"
              :disabled="readOnly"
              @click="emit('edit', task)">{{ tx(task.title) }}</button>
            <span
              v-if="task.is_milestone"
              class="flex items-center justify-center w-5 h-5 flex-shrink-0"
              :class="batchMilestoneColor(task.milestone_type)"
              :title="batchMilestoneLabel(task.milestone_type)">
              <Icon :name="batchMilestoneIcon(task.milestone_type)" class="w-4 h-4" />
            </span>
            <span v-if="task.duration_days" class="text-xs text-muted-foreground flex-shrink-0">{{ task.duration_days }}d</span>
            <span v-if="task.scheduled_date" class="text-xs text-muted-foreground flex-shrink-0 min-w-[40px] text-right">
              {{ batchTaskDayLabel(task.scheduled_date) }}
            </span>
            <!-- Not for a viewer -->
            <template v-if="!readOnly">
              <Icon v-if="taskSavingId === task.id" name="lucide:loader-circle" class="w-4 h-4 animate-spin text-muted-foreground flex-shrink-0" />
              <BatchTaskMenu
                v-else :name="tx(task.title)" with-subtask
                @add-subtask="openSubtask(task)" @edit="emit('edit', task)" @remove="remove(task)" />
            </template>
          </div>

          <!-- ── Sub-tasks ── -->
          <div v-if="subtasksOf(task.id).length > 0 || addingSubtaskFor === task.id" class="ml-7 border-l border-border/50 pl-3 space-y-0.5 mb-1">
            <div
              v-for="sub in subtasksOf(task.id)" :key="sub.id"
              data-testid="schedule-task-row" class="flex items-center gap-2 rounded-lg px-2 py-1 hover:bg-muted/30 transition-colors"
              :class="sub.completed_at ? 'opacity-60' : ''"
            >
              <button :aria-label="`Done: ${sub.title}`" :aria-pressed="!!sub.completed_at" :disabled="readOnly" class="flex flex-shrink-0 items-center justify-center pointer-coarse:min-h-10 pointer-coarse:min-w-10" @click="emit('toggle', sub)">
                <Icon v-if="sub.completed_at" name="lucide:circle-check" class="w-4 h-4 text-good" />
                <Icon v-else name="lucide:circle" class="w-4 h-4 text-muted-foreground/40 hover:text-primary" />
              </button>
              <button
                class="flex-1 min-w-0 truncate text-sm text-left pointer-coarse:min-h-10"
                :class="sub.completed_at ? 'line-through text-muted-foreground' : 'text-foreground/80'"
                :disabled="readOnly"
                @click="emit('edit', sub)">{{ sub.title }}</button>
              <span v-if="sub.scheduled_date" class="text-xs text-muted-foreground flex-shrink-0">
                {{ batchTaskDayLabel(sub.scheduled_date) }}
              </span>
              <template v-if="!readOnly">
                <Icon v-if="taskSavingId === sub.id" name="lucide:loader-circle" class="w-4 h-4 animate-spin text-muted-foreground flex-shrink-0" />
                <BatchTaskMenu v-else :name="sub.title" @edit="emit('edit', sub)" @remove="remove(sub)" />
              </template>
            </div>
            <!-- Inline add sub-task input -->
            <div v-if="addingSubtaskFor === task.id" class="flex items-center gap-2 px-2 py-1">
              <Icon name="lucide:circle" class="w-4 h-4 text-muted-foreground/30 flex-shrink-0" />
              <input
                ref="subtaskBox"
                v-model="newSubtaskTitle"
                aria-label="Sub-task title"
                class="min-w-0 flex-1 text-sm bg-transparent border-0 border-b border-primary/50 focus:border-primary focus:outline-none py-0.5 placeholder:text-muted-foreground/50"
                placeholder="Sub-task title… (Enter to save)"
                @keydown.enter="emit('add-subtask', task)"
                @keydown.escape="addingSubtaskFor = null; newSubtaskTitle = ''" />
              <button
                aria-label="Cancel"
                class="text-xs text-muted-foreground hover:text-foreground px-1 pointer-coarse:min-h-10 pointer-coarse:min-w-10"
                @click="addingSubtaskFor = null; newSubtaskTitle = ''">✕</button>
            </div>
          </div>
        </template>
      </div>
      <div v-if="!readOnly" class="flex items-center gap-2 pt-2 border-t border-border">
        <Icon name="lucide:circle" class="w-5 h-5 text-muted-foreground/30 flex-shrink-0" />
        <input
          v-model="newTaskTitle"
          aria-label="New task"
          class="min-w-0 flex-1 text-sm bg-transparent border-0 border-b border-transparent focus:border-primary focus:outline-none py-1 placeholder:text-muted-foreground/50"
          placeholder="Add a task… (Enter to save)"
          @keydown.enter="emit('add-task')" />
        <Button aria-label="Add" size="sm" variant="ghost" :disabled="!newTaskTitle.trim() || addingTask" @click="emit('add-task')">
          <Icon v-if="addingTask" name="lucide:loader-circle" class="w-4 h-4 animate-spin" />
          <Icon v-else name="lucide:plus" class="w-4 h-4" />
        </Button>
      </div>
      <ConfirmDialog ref="confirmDialog" />
    </CardContent>
  </Card>
</template>

<style scoped>
/* The page hides its buttons in print. These were the page's own buttons until
   the card moved here (#66), so the rule comes with them. */
@media print {
  button {
    display: none !important;
  }
}
</style>
