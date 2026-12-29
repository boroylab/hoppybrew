<script setup lang="ts">
import type { TooltipTriggerProps } from "radix-vue"
import { TooltipTrigger } from "radix-vue"
import { inject, ref } from "vue"
import { TOOLTIP_OPEN } from "./tap"

const props = defineProps<TooltipTriggerProps>()

/*
 * radix opens a tooltip for a mouse and for the keyboard, never for a finger,
 * and closes it on every click. So a tap opens it here, after radix has had
 * the click, and the next tap closes it.
 */
const open = inject(TOOLTIP_OPEN, ref(false))
let tapped = false
let wasOpen = false
const onPointerdown = (event: PointerEvent) => {
  tapped = event.pointerType === "touch"
  wasOpen = open.value
}
const onClick = () => {
  if (tapped) setTimeout(() => (open.value = !wasOpen))
  tapped = false
}
</script>

<template>
  <TooltipTrigger v-bind="props" @pointerdown="onPointerdown" @click="onClick">
    <slot />
  </TooltipTrigger>
</template>
