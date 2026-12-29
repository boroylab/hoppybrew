/**
 * A brew-day number box backed by its own text (#66).
 *
 * The box shows a string so partial entries like "5." stay typeable (binding
 * straight to the number reparsed "5." -> 5 and blocked the decimal). Each
 * keystroke keeps the text and hands the parsed number, or null for an empty
 * or unparsable box, to `apply`. A value set elsewhere (the same brew day on
 * another device, #212) comes into the box; the text of the one typed here
 * stays as typed.
 *
 * Extracted from BrewDayWorkflow.vue, where the mash pH, the chill
 * temperature and the three whirlpool boxes each carried a copy of this.
 */
import { ref, watch } from 'vue'
import { parseBrewDayNumber } from '@/composables/brewDay'

export function useBrewDayNumberBox(value: () => number | null, apply: (value: number | null) => void) {
  const asText = (n: number | null) => (n != null ? String(n) : '')
  const text = ref(asText(value()))
  watch(value, (n) => {
    if (parseBrewDayNumber(text.value) !== n) text.value = asText(n)
  })
  function onInput(v: string) {
    text.value = v
    apply(parseBrewDayNumber(v))
  }
  return { text, onInput }
}
