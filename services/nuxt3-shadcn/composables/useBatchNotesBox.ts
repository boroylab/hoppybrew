/**
 * The batch notes box: what is typed, what is stored, and when to write (#403).
 *
 * Extracted from `BatchPlanningPhase.vue` rather than left inline, for one
 * reason: the component is 4800 lines with a dozen fetches in `onMounted`, so
 * the rules below -- which are the whole of the #403 fix on the client side --
 * could not be tested without standing all of that up. Here they are 60 lines
 * and `test/composables/useBatchNotesBox.spec.ts` pins every one of them.
 *
 * The rules:
 *
 * 1. **The box follows the batch, but never eats an edit.** The parent
 *    refetches after every save, and the card lives inside a `<KeepAlive>`
 *    that survives both that and a move to another batch -- so the box has to
 *    track the prop rather than read it once at setup. It only does so while
 *    the box is clean: the box saves on blur, so unsaved text is live text.
 *    A different batch always wins, because its note is a different note.
 * 2. **Trimmed, and empty means null.** NULL is the one representation of "no
 *    note", the same rule `0070._as_notes` applies to the Brewfather import.
 *    Two representations would force the card to render an empty string as
 *    something, and the house rule is that a missing value is never shown as a
 *    value.
 * 3. **Unchanged text writes nothing.** Every blur used to fire a `PUT`
 *    whether anything had been typed or not -- harmless while `BatchUpdate`
 *    was dropping the key, a pointless write and a pointless refetch now that
 *    it lands.
 * 4. **Nobody's note is written over** (#307). A save says what the note was
 *    when the typing began, and the server keeps a newer one. Then `theirs` is
 *    that one, nothing is saved, and the brewer picks with `keep`.
 * 5. **Not saved is not forgotten.** Text the server did not take (no
 *    connection, a refusal) stays unsaved, and goes out when the box is next
 *    left. `unsent` says so, for the page to ask before it is left.
 */

import { computed, ref, watch, type ComputedRef, type Ref } from 'vue'

/** The part of a batch this needs. */
export interface NotesBoxBatch {
  id?: string | number
  notes?: string | null
}

export interface BatchNotesBox {
  /** Bound to the textarea with `v-model`. */
  text: Ref<string>
  /** What the server last told us is stored. Exposed for assertions. */
  saved: Ref<string>
  /** The note another device saved while this one was typed; null: no such thing. */
  theirs: Ref<string | null>
  /** The server did not take what is typed here: it is on this page only. */
  unsent: ComputedRef<boolean>
  /** Call on blur. Writes through `onSave` only when something changed. */
  flush: () => Promise<void>
  /** The brewer chose: what is typed here, or what the other device saved. */
  keep: (which: 'here' | 'there') => Promise<void>
}

/**
 * `onSave` gets the note and what it was before, and resolves the batch as it
 * is then, or null when it was not saved.
 */
export function useBatchNotesBox(
  batch: Ref<NotesBoxBatch | null | undefined>,
  onSave: (notes: string | null, before: string | null) => Promise<NotesBoxBatch | null>
): BatchNotesBox {
  const saved = ref<string>(batch.value?.notes ?? '')
  const text = ref<string>(saved.value)
  const theirs = ref<string | null>(null)
  const refused = ref(false)
  const unsent = computed(() => refused.value && text.value.trim() !== saved.value.trim())

  /** The note on its way to the server, and whether to look again after it. */
  let sending: string | null = null
  let again = false

  /** The server has `incoming` now. */
  function learn(incoming: string) {
    if (incoming === saved.value) return
    const typed = text.value !== saved.value
    saved.value = incoming
    // The answer to a save of this box is nobody else's note.
    if (incoming === sending) return
    if (!typed || text.value.trim() === incoming.trim()) {
      text.value = incoming
      theirs.value = null
    } else theirs.value = incoming
  }

  watch(
    () => [batch.value?.id, batch.value?.notes ?? ''] as const,
    ([id, incoming], previous) => {
      if (previous === undefined || id === previous[0]) return learn(incoming)
      saved.value = text.value = incoming
      theirs.value = null
      refused.value = false
    }
  )

  async function flush() {
    const typed = text.value.trim()
    if (typed === saved.value.trim()) {
      theirs.value = null
      return
    }
    if (theirs.value !== null) return
    if (sending !== null) {
      again = true
      return
    }
    text.value = typed
    sending = typed
    const id = batch.value?.id
    const answer = await onSave(typed || null, saved.value || null)
    if (batch.value?.id === id) {
      refused.value = !answer
      if (answer) learn(answer.notes ?? '')
    }
    sending = null
    if (!again) return
    again = false
    await flush()
  }

  async function keep(which: 'here' | 'there') {
    if (which === 'there') text.value = saved.value
    theirs.value = null
    await flush()
  }

  return { text, saved, theirs, unsent, flush, keep }
}
