import type { InjectionKey, Ref } from "vue"

/** Whether the tooltip is open: its trigger opens it on a tap. */
export const TOOLTIP_OPEN: InjectionKey<Ref<boolean>> = Symbol("tooltip open")
