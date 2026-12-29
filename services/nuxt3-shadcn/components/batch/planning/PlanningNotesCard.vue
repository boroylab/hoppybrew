<template>
  <Card>
    <CardHeader class="pb-3">
      <CardTitle class="flex items-center gap-2">
        <Icon name="mdi:note-text" class="h-5 w-5 text-muted-foreground" />
        Planning Notes
      </CardTitle>
    </CardHeader>
    <CardContent class="space-y-3">
      <Textarea
        v-model="notes"
        aria-label="Planning notes"
        data-testid="batch-notes"
        :readonly="readOnly"
        placeholder="Add any planning notes, modifications, or reminders for brew day..."
        class="min-h-[100px]"
        @blur="emit('blur')"
      />
      <div
        v-if="theirs != null"
        role="alert"
        class="rounded-lg border border-warn bg-warn/10 p-3 text-sm"
        data-testid="batch-notes-choice"
      >
        <p class="font-medium">Changed on another device too</p>
        <p class="text-muted-foreground">Your note above is not saved yet. The other device saved this:</p>
        <p class="mt-2 whitespace-pre-line break-words" data-testid="batch-notes-theirs">{{ theirs || 'No note' }}</p>
        <div class="mt-2 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
          <Button type="button" variant="outline" class="h-auto min-h-11 whitespace-normal bg-background" @click="emit('keep', 'there')">
            Use the other note
          </Button>
          <Button type="button" variant="outline" class="h-auto min-h-11 whitespace-normal bg-background" @click="emit('keep', 'here')">
            Save my note instead
          </Button>
        </div>
      </div>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * The batch's planning notes (#403, T8). The box's rules -- follow the saved
 * notes without eating an unsaved edit, save on blur -- are the page's
 * (`useBatchNotesBox`); this only lays the box out. Extracted from
 * BatchPlanningPhase.vue (#66).
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Icon } from '#components'

defineProps<{
  readOnly?: boolean
  /** What another device saved while this note was typed (#307). */
  theirs?: string | null
}>()

/** The notes as typed: `v-model`, straight into the page's notes box. */
const notes = defineModel<string>({ required: true })

const emit = defineEmits<{ blur: []; keep: [which: 'here' | 'there'] }>()
</script>
