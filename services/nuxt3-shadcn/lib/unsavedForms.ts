/**
 * The forms on screen with something typed and not saved (#253).
 *
 * A form says so itself (`askBeforeLeaving`, `useUnsavedForm`); `LeaveQuestion`
 * in app.vue asks before the page is left, and lets the browser ask before the
 * tab is closed. No edit is stored: a kept one could write old figures over a
 * recipe that was changed since. A new recipe is kept (`newRecipeDraft.ts`).
 */
import { computed, getCurrentScope, onScopeDispose, ref, shallowReactive, watch } from 'vue'

const forms = shallowReactive(new Set<() => boolean>())

export const somethingUnsaved = computed(() => [...forms].some((unsaved) => unsaved()))

/** Ask before leaving while `unsaved` holds. Called in `setup`; ends with the page. */
export function askBeforeLeaving(unsaved: () => boolean): void {
  if (!getCurrentScope()) return
  forms.add(unsaved)
  onScopeDispose(() => forms.delete(unsaved))
}

let going = false
export const askingIsOff = () => going

/** A page moves its own address while its form is open (an order is renamed): nothing is left. */
export async function withoutAsking(go: () => unknown): Promise<void> {
  going = true
  try {
    await go()
  } finally {
    going = false
  }
}

/**
 * The same for a form whose filled in state is `state`: unsaved while it
 * differs from how it was when the form opened. Returns a function to call
 * when it was saved, or filled in anew, by the page itself.
 */
export function useUnsavedForm(state: () => unknown, open: () => boolean = () => true): () => void {
  const now = () => JSON.stringify(state())
  const start = ref(now())
  const settled = () => {
    start.value = now()
  }
  // After the form is on screen: a box may put its own first choice in.
  watch(open, (isOpen) => isOpen && settled(), { flush: 'post' })
  askBeforeLeaving(() => open() && now() !== start.value)
  return settled
}
