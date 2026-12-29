<script setup lang="ts">
/**
 * Keeps what was typed in a dialog from going with one tap beside it.
 *
 * Inside every dialog that is open (`DialogContent`, `AlertDialogContent`), so
 * no form has to think of it. While a box differs from how it was found, a tap
 * outside, Escape and the cross ask first, and so do Back and a reload
 * (`lib/unsavedForms.ts`). Cancel and Save close as they always did.
 */
import { DialogClose } from 'radix-vue'
import { onBeforeUnmount, onMounted, ref, shallowRef, triggerRef, type ComponentPublicInstance } from 'vue'
import { askFirst } from '@/lib/askFirst'
import { tx } from '@/lib/translate'
import { askBeforeLeaving } from '@/lib/unsavedForms'

const props = defineProps<{ unsaved?: boolean }>()

type Box = HTMLInputElement | HTMLTextAreaElement

const NOT_TYPED = ['button', 'checkbox', 'file', 'radio', 'range', 'search', 'submit']
const boxOf = (event: Event): Box | null => {
  const el = event.target
  if (el instanceof HTMLTextAreaElement) return el
  return el instanceof HTMLInputElement && !NOT_TYPED.includes(el.type) ? el : null
}

/**
 * What a box held before the first key: what it held when the brewer came to it,
 * or what the window itself has put in it since (the shop's pack for an amount).
 * It counts from the first key on, not before (#468).
 */
const before = new WeakMap<Box, string>()
const found = shallowRef(new Map<Box, string>())
const come = (event: Event) => {
  const box = boxOf(event)
  if (box && !found.value.has(box)) before.set(box, box.value)
}
const changed = (event: Event) => {
  const box = boxOf(event)
  if (!box) return
  if (!found.value.has(box)) found.value.set(box, before.get(box) ?? box.defaultValue)
  triggerRef(found)
}
const typed = () => props.unsaved || [...found.value].some(([box, was]) => box.value !== was)

const closer = ref<ComponentPublicInstance | null>(null)
const marker = () => closer.value?.$el as HTMLElement | undefined
const closing = ref(false)
let content: HTMLElement | null = null
let watching: MutationObserver | null = null
onMounted(() => {
  content = marker()?.parentElement ?? null
  if (!content) return
  content.addEventListener('focusin', come)
  content.addEventListener('beforeinput', come)
  content.addEventListener('input', changed)
  // Closed by a button and still fading out: there is nothing left to ask.
  watching = new MutationObserver(() => (closing.value = content?.dataset.state === 'closed'))
  watching.observe(content, { attributeFilter: ['data-state'] })
})
onBeforeUnmount(() => watching?.disconnect())

askBeforeLeaving(() => !closing.value && typed())

/** Stops what would close the dialog, and closes it after a yes. */
async function hold(event: Event) {
  if (event.defaultPrevented || !typed()) return
  event.preventDefault()
  event.stopPropagation()
  const sure = await askFirst({
    title: tx('Close without saving?'),
    description: tx('What you typed here is not saved yet. It is lost when you close this.'),
    confirmLabel: tx('Close without saving'),
    cancelLabel: tx('Keep editing'),
  })
  if (sure) marker()?.click()
}
defineExpose({ hold })
</script>

<template>
  <DialogClose ref="closer" as="span" hidden aria-hidden="true" />
</template>
