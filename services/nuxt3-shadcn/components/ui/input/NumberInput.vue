<script setup lang="ts">
/**
 * The number box: what `<Input type="number">` renders (#257).
 *
 * A text box with the number keypad rather than the browser's own number box,
 * which reads a comma by the browser's language, changes its figure when the
 * page is scrolled over it, and hands an unreadable text over as "empty". This
 * one gives its `v-model` a number, or '' when it is empty -- as `v-model`
 * did with `type="number"` -- and never holds a text it can't read.
 */
import { computed, ref, useAttrs, watch } from 'vue'
import { gravityOf, isGravity, numberOf, numberText, stepped } from '@/lib/numberBox'
import { tx } from '@/lib/translate'

defineOptions({ inheritAttrs: false })

const props = defineProps<{
  defaultValue?: string | number
  modelValue?: string | number | null
  /** The box is for a gravity: 1050 is understood as 1.050. */
  gravity?: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [value: string | number] }>()

const attrs = useAttrs()
const limit = (name: 'min' | 'max'): number | undefined => {
  const value = attrs[name]
  return value === undefined || value === null || value === '' || Number.isNaN(Number(value))
    ? undefined
    : Number(value)
}

/** The box's attributes. `step`, `min` and `max` do nothing on a text box: they are read here. */
const boxAttrs = computed(() => {
  const rest = { ...attrs }
  for (const name of ['type', 'modelModifiers']) delete rest[name]
  return rest
})

const shown = (value: unknown) => (value === null || value === undefined ? '' : String(value))
const text = ref(shown(props.modelValue ?? props.defaultValue))
const figure = (from: string) => {
  const number = numberOf(from)
  return props.gravity && number !== null ? gravityOf(number) : number
}
const value = computed(() => figure(text.value))

// The brewer's own way of writing stays: "5,40" isn't turned into "5.4" by the
// 5.4 that comes back. Only another figure replaces it.
watch(
  () => props.modelValue,
  (next) => {
    if (figure(shown(next)) !== value.value) text.value = shown(next)
  }
)

/** Why a form can't be sent with this figure; '' when it can. */
const problem = computed(() => {
  const number = value.value
  if (number === null) return ''
  const min = limit('min')
  const max = limit('max')
  if (min !== undefined && number < min) return tx('The smallest value here is {0}.', [min])
  if (max !== undefined && number > max) return tx('The largest value here is {0}.', [max])
  if (props.gravity && !isGravity(number)) return tx('Write the gravity like 1.050.')
  // A box that says it counts in ones holds a count: a batch number, minutes.
  if (String(attrs.step) === '1' && !Number.isInteger(number)) return tx('Enter a whole number.')
  return ''
})

const box = ref<HTMLInputElement | null>(null)
watch([box, problem], () => box.value?.setCustomValidity(problem.value), { flush: 'post' })

const onInput = (event: Event) => {
  const el = event.target as HTMLInputElement
  const next = numberText(el.value)
  if (next === null) {
    // Not a number: the box keeps what it had, with the cursor where it was.
    const at = Math.max(0, (el.selectionStart ?? text.value.length) - (el.value.length - text.value.length))
    el.value = text.value
    el.setSelectionRange(at, at)
    return
  }
  if (next !== el.value) el.value = next
  text.value = next
  emit('update:modelValue', value.value ?? '')
}

/**
 * A lone "-" or "," is not a figure: it goes when the box is left. And a 1050
 * is shown as the 1.050 it was taken for.
 */
const onBlur = () => {
  if (value.value === null) text.value = ''
  else if (value.value !== numberOf(text.value)) text.value = value.value.toFixed(3)
}

const onKeydown = (event: KeyboardEvent) => {
  if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
  const el = event.target as HTMLInputElement
  if (el.readOnly || el.disabled) return
  event.preventDefault()
  const step = Number(attrs.step) > 0 ? Number(attrs.step) : 1
  el.value = String(stepped(value.value, step, event.key === 'ArrowUp' ? 1 : -1, limit('min'), limit('max')))
  // As the browser's own box does: both events, so a form listening to either
  // hears of it.
  el.dispatchEvent(new Event('input', { bubbles: true }))
  el.dispatchEvent(new Event('change', { bubbles: true }))
}
</script>

<template>
  <!-- v-bind last: a form's own @input then runs after the number is handed over. -->
  <!-- eslint-disable vue/attributes-order -->
  <input
    ref="box"
    type="text"
    role="spinbutton"
    inputmode="decimal"
    autocomplete="off"
    :aria-valuenow="value ?? undefined"
    :aria-valuemin="limit('min')"
    :aria-valuemax="limit('max')"
    :value="text"
    @input="onInput"
    @blur="onBlur"
    @keydown="onKeydown"
    v-bind="boxAttrs"
  />
</template>
