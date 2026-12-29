<script setup lang="ts">
/**
 * "Leave without saving?" (#253): asked once for the whole app, when a page
 * with something typed and not saved (`lib/unsavedForms.ts`) is left by a
 * link, the menu or Back. A closed or reloaded tab gets the browser's own
 * question; it allows no other.
 */
import { onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { tx } from '@/lib/translate'
import { askingIsOff, somethingUnsaved } from '@/lib/unsavedForms'

const dialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)

const stopAsking = useRouter().beforeEach(async (to, from) => {
  // Only the query changed (`?edit=1`, a tab): the page and its form stay.
  if (to.path === from.path || askingIsOff() || !somethingUnsaved.value || !dialog.value) return true
  return dialog.value.ask({
    title: tx('Leave without saving?'),
    description: tx('What you typed here is not saved yet. It is lost when you leave.'),
    confirmLabel: tx('Leave without saving'),
    cancelLabel: tx('Stay here'),
  })
})

const warn = (event: BeforeUnloadEvent) => event.preventDefault()
watch(
  somethingUnsaved,
  (unsaved) => {
    if (unsaved) window.addEventListener('beforeunload', warn)
    else window.removeEventListener('beforeunload', warn)
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  stopAsking()
  window.removeEventListener('beforeunload', warn)
})
</script>

<template>
  <ConfirmDialog ref="dialog" />
</template>
