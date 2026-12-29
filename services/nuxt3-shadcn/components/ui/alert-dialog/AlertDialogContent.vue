<script setup lang="ts">
import { type HTMLAttributes, computed, ref } from 'vue'
import {
  AlertDialogContent,
  type AlertDialogContentEmits,
  type AlertDialogContentProps,
  AlertDialogOverlay,
  AlertDialogPortal,
  useForwardPropsEmits,
} from 'radix-vue'
import DialogTyped from '@/components/ui/dialog/DialogTyped.vue'
import { useDialogFocusReturn } from '@/composables/useDialogFocusReturn'
import { cn } from '@/lib/utils'

const props = defineProps<
  AlertDialogContentProps & {
    class?: HTMLAttributes['class']
    /** A form that saves as you type: closing loses nothing. */
    nothingToSave?: boolean
    /** Something was chosen that no box holds (flavours, say): counts as typed. */
    unsaved?: boolean
    /** A question about what is on screen: above a dialog that is open too. */
    onTop?: boolean
  }
>()
const emits = defineEmits<AlertDialogContentEmits>()
const { rememberOpener, returnFocus } = useDialogFocusReturn()

const delegatedProps = computed(() => {
  const { class: _, nothingToSave: _saved, onTop: _top, unsaved: _unsaved, ...delegated } = props

  return delegated
})

const forwarded = useForwardPropsEmits(delegatedProps, emits)
const typed = ref<InstanceType<typeof DialogTyped> | null>(null)
</script>

<template>
  <AlertDialogPortal>
    <AlertDialogOverlay
      class="fixed inset-0 bg-black/80 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0"
      :class="onTop ? 'z-[60]' : 'z-50'"
    />
    <AlertDialogContent
      v-bind="forwarded"
      :class="
        cn(
          'fixed left-1/2 top-1/2 z-50 grid w-full max-w-lg -translate-x-1/2 -translate-y-1/2 gap-4 border bg-background p-6 shadow-lg duration-200 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[state=closed]:slide-out-to-left-1/2 data-[state=closed]:slide-out-to-top-[48%] data-[state=open]:slide-in-from-left-1/2 data-[state=open]:slide-in-from-top-[48%] sm:rounded-lg',
          // A phone on its side: never taller than the screen (#180).
          '[@media(max-height:500px)]:max-h-[100dvh] [@media(max-height:500px)]:overflow-y-auto',
          onTop && 'z-[60]',
          props.class
        )
      "
      @escape-key-down="typed?.hold($event)"
      @open-auto-focus="rememberOpener"
      @close-auto-focus="returnFocus"
    >
      <slot />
      <DialogTyped v-if="!nothingToSave" ref="typed" :unsaved="unsaved" />
    </AlertDialogContent>
  </AlertDialogPortal>
</template>
