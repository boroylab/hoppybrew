<script setup lang="ts">
import type { TooltipRootEmits, TooltipRootProps } from "radix-vue"
import { TooltipRoot, useForwardPropsEmits } from "radix-vue"
import { provide, ref } from "vue"
import { TOOLTIP_OPEN } from "./tap"

const props = defineProps<Omit<TooltipRootProps, "open">>()
const emits = defineEmits<TooltipRootEmits>()

const forwarded = useForwardPropsEmits(props, emits)
const open = ref(false)
provide(TOOLTIP_OPEN, open)
</script>

<template>
  <TooltipRoot v-bind="forwarded" v-model:open="open">
    <slot />
  </TooltipRoot>
</template>
