<script setup lang="ts">
import { onMounted, ref, useId, type ComponentPublicInstance, type HTMLAttributes } from 'vue'
import { Primitive, type PrimitiveProps } from 'radix-vue'
import { cn } from '@/lib/utils'

interface Props extends PrimitiveProps {
  for?: string
  class?: HTMLAttributes['class']
}

const props = withDefaults(defineProps<Props>(), {
  as: 'label',
})

/*
 * A label without `for` belongs to the box that follows it in the same block.
 * Many forms are written that way: tapping the label did nothing, and a screen
 * reader read the box without a name.
 */
const BOX = 'input:not([type="hidden"]):not([aria-hidden="true"]), textarea, select:not([aria-hidden="true"]), button[role="combobox"]'
const label = ref<ComponentPublicInstance | null>(null)
const id = useId()
onMounted(() => {
  const el: unknown = label.value?.$el
  if (props.for || !(el instanceof HTMLLabelElement) || el.control) return
  let next = el.nextElementSibling
  while (next && next.tagName !== 'LABEL') {
    const box = next.matches(BOX) ? next : next.querySelector(BOX)
    if (box) {
      if ((box as HTMLInputElement).labels?.length || box.hasAttribute('aria-label')) return
      box.id ||= id
      el.htmlFor = box.id
      return
    }
    next = next.nextElementSibling
  }
})
</script>

<template>
  <Primitive
    ref="label"
    :as="as"
    :as-child="asChild"
    :for="props.for"
    :class="
      cn(
        'text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70',
        props.class
      )
    "
  >
    <slot />
  </Primitive>
</template>
