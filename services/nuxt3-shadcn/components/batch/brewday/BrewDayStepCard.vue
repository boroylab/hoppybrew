<script setup lang="ts">
/**
 * One collapsible step card of the brewing phase: its icon and name, a
 * chevron, and its contents while it is open.
 *
 * The guided brew day drew this inline for each of its five phases
 * (BrewDayWorkflow.vue); it is a component so the must workflow of a cider
 * batch (must/MustWorkflow.vue) shows its steps in the same card and not in
 * a copy of it. The markup is what the brew day rendered.
 *
 * The contents are drawn when the card is first opened and only hidden after
 * that, so a figure typed in it is still there (#306).
 *
 * `readOnly` switches every box and button of the contents off (#309): a
 * disabled `<fieldset>` does that for whatever is in it. Opening and closing
 * the card stays.
 */
import { ref, watch } from 'vue'
import { Card, CardContent } from '@/components/ui/card'

const props = defineProps<{
  icon: string
  label: string
  open: boolean
  /** The brewing steps' boxes and buttons are not for a viewer. */
  readOnly?: boolean
}>()

defineEmits<{ toggle: [] }>()

const opened = ref(false)
watch(() => props.open, (open) => (opened.value ||= open), { immediate: true })
</script>

<template>
  <Card>
    <button
      type="button"
      class="flex w-full items-center justify-between gap-3 px-4 py-3 text-left"
      @click="$emit('toggle')"
    >
      <span class="flex items-center gap-2.5">
        <Icon :name="icon" class="h-5 w-5 text-stage-brewing" />
        <span class="font-medium">{{ label }}</span>
        <slot name="badge" />
      </span>
      <Icon
        name="lucide:chevron-down"
        class="h-4 w-4 text-muted-foreground transition-transform"
        :class="open ? 'rotate-180' : ''"
      />
    </button>

    <CardContent v-if="opened" v-show="open" class="border-t pt-3">
      <fieldset v-if="readOnly" disabled class="min-w-0">
        <slot />
      </fieldset>
      <slot v-else />
    </CardContent>
  </Card>
</template>
