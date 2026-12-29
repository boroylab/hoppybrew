<script setup lang="ts">
/**
 * What of this brew day, or of the plan (#352), is not saved, at the top of it
 * (#211, #212).
 *
 * Two things, and nothing at all while saving goes as it should:
 *
 * - **no connection**: what waits on this device, by name. It is sent by
 *   itself (`useBatchOutbox`), so there is nothing to press;
 * - **a choice**: the same thing was entered on another device too, or the
 *   server refused it. Both values are shown and the brewer picks; neither is
 *   dropped without asking.
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import { useBatchOutbox } from '@/composables/useBatchOutbox'
import { brewDayChangeText } from '@/lib/brewDayChanges'
import { isUndecided } from '@/lib/unsavedChanges'

const props = defineProps<{ batchId: number | string | null | undefined }>()
const { unsaved, delayed, kept, decide } = useBatchOutbox()

const changes = computed(() =>
  Object.entries(unsaved(props.batchId)).flatMap(([path, change]) => {
    const text = brewDayChangeText(path)
    return text ? [{ path, change, ...text }] : []
  })
)
const waiting = computed(() =>
  delayed(props.batchId)
    ? [...new Set(changes.value.filter(({ change }) => !isUndecided(change)).map(({ label }) => label))]
    : []
)
const choices = computed(() =>
  changes.value
    .filter(({ change }) => isUndecided(change))
    .map(({ path, label, change, say }) => ({
      path,
      label,
      problem: change.problem,
      here: say(change.to),
      there: say('theirs' in change ? change.theirs : change.from),
    }))
)
const choose = (path: string, keep: 'here' | 'there') => decide(props.batchId!, path, keep)
</script>

<template>
  <div v-if="waiting.length || choices.length" class="space-y-2" data-testid="brewday-unsaved">
    <div
      v-if="waiting.length"
      role="status"
      class="flex items-start gap-2 rounded-lg border border-warn bg-warn/10 p-3 text-sm"
      data-testid="brewday-waiting"
    >
      <Icon name="lucide:cloud-off" class="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
      <div class="min-w-0">
        <p class="font-medium">{{ `Not saved yet: ${waiting.join(', ')}` }}</p>
        <p v-if="kept" class="text-muted-foreground">
          Kept on this device and sent when the connection is back.
        </p>
        <p v-else class="text-muted-foreground">
          Keep this page open until the connection is back. This browser does not let HoppyBrew keep it any longer.
        </p>
      </div>
    </div>

    <div
      v-for="choice in choices"
      :key="choice.path"
      role="alert"
      class="rounded-lg border border-warn bg-warn/10 p-3 text-sm"
      :data-testid="`brewday-choice-${choice.path}`"
    >
      <p class="font-medium">
        {{ choice.problem
          ? `${choice.label}: not saved`
          : `${choice.label}: changed on another device too` }}
      </p>
      <p class="text-muted-foreground">{{ choice.problem ?? 'Which one is right?' }}</p>
      <div class="mt-2 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        <Button
          type="button"
          variant="outline"
          class="h-auto min-h-11 whitespace-normal bg-background"
          @click="choose(choice.path, 'there')"
        >
          {{ choice.problem ? `Go back to ${choice.there}` : `Keep ${choice.there} (other device)` }}
        </Button>
        <Button
          type="button"
          variant="outline"
          class="h-auto min-h-11 whitespace-normal bg-background"
          @click="choose(choice.path, 'here')"
        >
          {{ choice.problem ? `Try ${choice.here} again` : `Keep ${choice.here} (this device)` }}
        </Button>
      </div>
    </div>
  </div>
</template>
