/**
 * The batch notes box (#403, T8).
 *
 * The box on the planning card saved into nothing: `BatchUpdate` had no
 * `notes` field, pydantic drops what it does not declare, so the request
 * returned 200 and the next load showed an empty box. `0069`/`0070` give it a
 * column; these are the client-side rules that make it behave once it has one.
 *
 * Tested through `useBatchNotesBox` rather than by mounting
 * `BatchPlanningPhase.vue` -- 4800 lines with a dozen fetches in `onMounted`,
 * which is exactly why the rules were extracted. What is asserted is the
 * payload that actually reaches `emit('update-batch', ...)` and the text that
 * actually ends up in the box.
 */

import { describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { nextTick, ref } from 'vue'

import {
  useBatchNotesBox,
  type NotesBoxBatch,
} from '@/composables/useBatchNotesBox'

function box(initial: NotesBoxBatch | null = { id: 7, notes: null }) {
  const batch = ref<NotesBoxBatch | null>(initial)
  /** The server: it takes the note, and answers with the batch. */
  const onSave = vi.fn(
    async (notes: string | null, _before: string | null): Promise<NotesBoxBatch | null> => ({ id: batch.value?.id, notes })
  )
  return { batch, onSave, ...useBatchNotesBox(batch, onSave) }
}

describe('the notes box loads what was saved', () => {
  it('starts empty when the batch has no note', () => {
    const { text, saved } = box()

    expect(text.value).toBe('')
    expect(saved.value).toBe('')
  })

  it('starts with the stored note', () => {
    // The half of #403 that was visible: this was always empty, because
    // `notes` never came back from the API.
    const { text } = box({ id: 7, notes: 'Forgot the Irish moss.' })

    expect(text.value).toBe('Forgot the Irish moss.')
  })

  it('follows the batch when a refetch brings a new note', async () => {
    const { batch, text } = box()

    batch.value = { id: 7, notes: 'Arrived from the server.' }
    await nextTick()

    expect(text.value).toBe('Arrived from the server.')
  })
})

describe('the notes box does not eat an unsaved edit', () => {
  it('keeps live text when the same batch is refetched', async () => {
    // The parent refetches after every save, and the box only saves on blur --
    // so text that has been typed and not blurred is live text.
    const { batch, text } = box({ id: 7, notes: 'Stored.' })
    text.value = 'Half-typed and not blurred yet'

    batch.value = { id: 7, notes: 'Stored.' }
    await nextTick()

    expect(text.value).toBe('Half-typed and not blurred yet')
  })

  it('replaces live text when the batch itself changes', async () => {
    // A different batch's note is a different note; showing batch 7's
    // half-typed text on batch 8 would be worse than losing the draft.
    const { batch, text } = box({ id: 7, notes: 'Seven.' })
    text.value = 'Draft on seven'

    batch.value = { id: 8, notes: 'Eight.' }
    await nextTick()

    expect(text.value).toBe('Eight.')
  })
})

describe('what the box writes', () => {
  it('sends the trimmed note', () => {
    const { text, flush, onSave } = box()
    text.value = '  pH 5.35 at mash in.  '

    flush()

    expect(onSave).toHaveBeenCalledTimes(1)
    expect(onSave).toHaveBeenCalledWith('pH 5.35 at mash in.', null)
    // And the box shows what was stored, not what was typed.
    expect(text.value).toBe('pH 5.35 at mash in.')
  })

  it('sends null when the box is emptied, not an empty string', () => {
    // NULL is the one representation of "no note", the same rule
    // `0070._as_notes` applies to the import. An empty string would render as
    // a note that says nothing.
    const { text, flush, onSave } = box({ id: 7, notes: 'Delete me.' })
    text.value = ''

    flush()

    expect(onSave).toHaveBeenCalledWith(null, 'Delete me.')
  })

  it('sends null when the box holds only whitespace', () => {
    const { text, flush, onSave } = box({ id: 7, notes: 'Delete me.' })
    text.value = '   \n  '

    flush()

    expect(onSave).toHaveBeenCalledWith(null, 'Delete me.')
    expect(text.value).toBe('')
  })

  it('writes nothing when nothing changed', () => {
    // Every blur used to fire a PUT. Harmless while the key was being
    // dropped; a pointless write and a pointless refetch now that it lands.
    const { flush, onSave } = box({ id: 7, notes: 'Unchanged.' })

    flush()
    flush()

    expect(onSave).not.toHaveBeenCalled()
  })

  it('writes nothing when only surrounding whitespace changed', () => {
    const { text, flush, onSave } = box({ id: 7, notes: 'Unchanged.' })
    text.value = '  Unchanged.  '

    flush()

    expect(onSave).not.toHaveBeenCalled()
  })

  it('writes again after the note really changes, one save after the other', async () => {
    const { text, flush, onSave } = box({ id: 7, notes: 'First.' })

    text.value = 'Second.'
    flush()
    flush()
    text.value = 'Third.'
    flush()
    await flushPromises()

    // The second is typed over this page's own first one, not over 'First.'.
    expect(onSave.mock.calls).toEqual([['Second.', 'First.'], ['Third.', 'Second.']])
    expect(text.value).toBe('Third.')
  })

  it('keeps what was not saved, and sends it when the box is next left', async () => {
    const { text, flush, onSave } = box({ id: 7, notes: 'First.' })
    onSave.mockResolvedValueOnce(null)
    text.value = 'Second.'
    await flush()
    expect(text.value).toBe('Second.')

    await flush()

    expect(onSave.mock.calls).toEqual([['Second.', 'First.'], ['Second.', 'First.']])
  })

  it('does not send an empty note for a batch that never had one', () => {
    // Opening the card and clicking away must not write anything at all --
    // least of all an empty string onto a column whose NULL means "no note".
    const { flush, onSave } = box()

    flush()

    expect(onSave).not.toHaveBeenCalled()
  })
})

describe('a missing batch', () => {
  it('starts empty rather than throwing', () => {
    const { text, saved } = box(null)

    expect(text.value).toBe('')
    expect(saved.value).toBe('')
  })
})

describe('a note written on another device too (#307)', () => {
  /** This page showed no note; the server has one by now. */
  const conflict = async () => {
    const it = box()
    it.onSave.mockResolvedValueOnce({ id: 7, notes: 'Mash at 67' })
    it.text.value = 'Buy ice'
    await it.flush()
    return it
  }

  it('shows both and saves neither over the other', async () => {
    const { text, theirs, flush, onSave } = await conflict()
    expect([text.value, theirs.value]).toEqual(['Buy ice', 'Mash at 67'])
    // Leaving the box again does not decide it.
    await flush()
    expect(onSave).toHaveBeenCalledTimes(1)
  })

  it('takes the other note', async () => {
    const { text, theirs, keep, onSave } = await conflict()
    await keep('there')
    expect([text.value, theirs.value]).toEqual(['Mash at 67', null])
    expect(onSave).toHaveBeenCalledTimes(1)
  })

  it('saves this note over the one that was shown', async () => {
    const { text, theirs, keep, onSave } = await conflict()
    await keep('here')
    expect(onSave).toHaveBeenLastCalledWith('Buy ice', 'Mash at 67')
    expect([text.value, theirs.value]).toEqual(['Buy ice', null])
  })

  it('is seen while typing, when the page looks for newer', async () => {
    const { batch, text, theirs, flush, onSave } = box()
    text.value = 'Buy i'
    batch.value = { id: 7, notes: 'Mash at 67' }
    await nextTick()
    expect([text.value, theirs.value]).toEqual(['Buy i', 'Mash at 67'])
    await flush()
    expect(onSave).not.toHaveBeenCalled()
  })

  it("does not take this page's own save for one", async () => {
    const { batch, text, theirs, flush, onSave } = box()
    onSave.mockImplementationOnce(async (notes) => {
      batch.value = { id: 7, notes }
      text.value = 'Buy ice and gas'
      await nextTick()
      return batch.value
    })
    text.value = 'Buy ice'
    await flush()
    expect([text.value, theirs.value]).toEqual(['Buy ice and gas', null])
  })
})

describe('a note the server did not take', () => {
  it('counts as unsent until it is saved, so the page asks before it is left', async () => {
    const { text, unsent, onSave, flush } = box({ id: 7, notes: 'Old.' })
    onSave.mockResolvedValueOnce(null)

    text.value = 'Milled finer this time.'
    expect(unsent.value).toBe(false) // being typed: leaving the box saves it
    await flush()
    expect(unsent.value).toBe(true)
    expect(text.value).toBe('Milled finer this time.')

    await flush()
    expect(unsent.value).toBe(false)
    expect(onSave).toHaveBeenCalledTimes(2)
  })

  it('is no longer unsent when the brewer types the old note back, or another batch is shown', async () => {
    const { batch, text, unsent, onSave, flush } = box({ id: 7, notes: 'Old.' })
    onSave.mockResolvedValue(null)
    text.value = 'New.'
    await flush()
    text.value = 'Old.'
    expect(unsent.value).toBe(false)

    text.value = 'New.'
    expect(unsent.value).toBe(true)
    batch.value = { id: 8, notes: null }
    await nextTick()
    expect(unsent.value).toBe(false)
  })
})
