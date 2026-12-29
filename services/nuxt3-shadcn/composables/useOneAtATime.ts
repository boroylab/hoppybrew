/**
 * One request at a time for a form (#281).
 *
 * Several forms did nothing about a second press while the first was still
 * being answered: a double click on Record Purchase put 20 kg in stock
 * instead of 10. `once` wraps what the button does, so a press while it runs
 * is dropped, and `busy` is for the button's `:disabled`. Actions wrapped by
 * the same call share the lock.
 */
import { ref } from 'vue'

export function useOneAtATime() {
  const busy = ref(false)

  const once =
    <A extends unknown[]>(action: (...args: A) => Promise<void>) =>
    async (...args: A): Promise<void> => {
      if (busy.value) return
      busy.value = true
      try {
        await action(...args)
      } finally {
        busy.value = false
      }
    }

  return { busy, once }
}
