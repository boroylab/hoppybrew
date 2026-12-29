<template>
  <Dialog :open="open" @update:open="$emit('update:open', $event)">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Edit Batch</DialogTitle>
        <DialogDescription>Update batch information</DialogDescription>
      </DialogHeader>

      <div class="space-y-4">
        <div>
          <label for="batch-edit-name" class="text-sm font-medium">Batch Name</label>
          <Input id="batch-edit-name" v-model="formData.batch_name" />
        </div>
        <div>
          <label for="batch-edit-brewer" class="text-sm font-medium">Brewer</label>
          <Input id="batch-edit-brewer" v-model="formData.brewer" />
        </div>
        <div>
          <label for="batch-edit-size" class="text-sm font-medium">Batch Size (L)</label>
          <Input id="batch-edit-size" v-model="formData.batch_size" type="number" min="0" step="0.1" />
          <p class="mt-1 text-xs text-muted-foreground">
            A new size scales every malt, hop and misc amount with it.
          </p>
        </div>
        <div>
          <label for="batch-edit-date" class="text-sm font-medium">Brew Date</label>
          <Input id="batch-edit-date" v-model="formData.brew_date" type="datetime-local" />
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="$emit('update:open', false)"
          >Cancel</Button
        >
        <Button :disabled="busy" @click="save">
          {{ busy ? 'Saving…' : 'Save' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { fromLocalInput, toLocalInput } from '@/composables/batchAnnotations'
import { calendarDay } from '@/composables/calendarDay'
import { isDayOnly } from '@/lib/dates'
import type { Batch } from '@/composables/useBatches'

const props = defineProps<{
  open: boolean
  batch: Batch | null
  /** A save is in flight: the page closes the dialog when it is done (#636). */
  busy?: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  save: [data: Partial<Batch>]
}>()

// The box is an `<input type="datetime-local">`: local wall-clock time, without
// a zone. The API takes a time without one for UTC, so it is sent as an instant
// (#239). A brew date can also be a day without a time, stored as midnight UTC
// (`calendarDay`): the new-batch form writes those. That is 00:00 here, both ways.
const brewDateInput = (value: string | null | undefined): string =>
  value && isDayOnly(value) ? `${calendarDay(value)}T00:00` : toLocalInput(value)

const brewDateToSend = (typed: string): string | undefined => {
  if (typed.endsWith('T00:00')) return typed.slice(0, 10)
  const at = fromLocalInput(typed) ?? undefined
  // A typed time that is midnight UTC (19:00 in New York) would read as a day.
  return at && isDayOnly(at) ? at.replace('00.000Z', '01Z') : at
}

const formFor = (batch: Batch | null) => ({
  batch_name: batch?.batch_name || '',
  brewer: batch?.brewer || '',
  batch_size: batch?.batch_size || 0,
  brew_date: brewDateInput(batch?.brew_date),
})

const formData = ref(formFor(props.batch))
/** What the boxes held when the window opened: only what differs is saved. */
let opened = { ...formData.value }

// On every opening, not when the batch changes: a cancelled edit stayed in the
// boxes, and the next Save applied it (#236). Not while it is open either: a
// save that went half through reloads the batch, and what was typed stays.
watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return
    formData.value = formFor(props.batch)
    opened = { ...formData.value }
  }
)

const save = () => {
  // A field nobody touched is left out, so a brew date keeps its seconds: the
  // box only holds minutes, and sending it back would round every batch's brew
  // date on an unrelated edit. An emptied date is left out too -- the column is
  // NOT NULL.
  const form = formData.value
  const changed: Partial<Batch> = {}
  if (form.batch_name !== opened.batch_name) changed.batch_name = form.batch_name
  if (form.brewer !== opened.brewer) changed.brewer = form.brewer
  if (form.batch_size !== opened.batch_size) changed.batch_size = form.batch_size
  if (form.brew_date && form.brew_date !== opened.brew_date) changed.brew_date = brewDateToSend(form.brew_date)
  emit('save', changed)
}
</script>
