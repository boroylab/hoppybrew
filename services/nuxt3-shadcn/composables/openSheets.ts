/**
 * Whether a sheet of the batch page is open.
 *
 * The page follows the batch into its next phase, also when another device
 * moved it there. Under an open sheet that would take the sheet's batch away
 * from it: what was typed could not be saved any more (#235). So the page
 * waits until the sheet is closed (`useBatchDetail`).
 */
import { computed, onScopeDispose, ref, watch } from 'vue'

const openSheets = ref(0)

export const sheetIsOpen = computed(() => openSheets.value > 0)

/** Call in a sheet's setup with whether it is open. */
export function useOpenSheet(isOpen: () => boolean) {
  let counted = false
  const count = (now: boolean) => {
    if (now === counted) return
    counted = now
    openSheets.value += now ? 1 : -1
  }
  watch(isOpen, count, { immediate: true, flush: 'sync' })
  onScopeDispose(() => count(false))
}
