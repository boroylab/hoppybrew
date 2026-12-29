/**
 * A form that is filled again from the server without losing what is typed in
 * it (#401): a field that differs from what it was filled with was typed.
 */
import { ref, shallowRef, type Ref } from 'vue'

export function useTypedForm<T extends object>(initial: T) {
  const form = ref({ ...initial }) as Ref<T>
  const shown = shallowRef<object>({ ...initial })
  const typed = () =>
    Object.entries(form.value).filter(([field, value]) => value !== (shown.value as Record<string, unknown>)[field])
  return {
    form,
    /** The fields that were typed: a save sends these, not what somebody else may have changed. */
    typed: () => Object.fromEntries(typed()) as Partial<T>,
    isTyped: () => typed().length > 0,
    /** The form was saved: the next `fill` replaces all of it. */
    saved: () => { shown.value = { ...form.value } },
    fill: (fresh: T) => {
      const kept = Object.fromEntries(typed())
      shown.value = { ...fresh }
      form.value = { ...fresh, ...kept }
    },
  }
}
