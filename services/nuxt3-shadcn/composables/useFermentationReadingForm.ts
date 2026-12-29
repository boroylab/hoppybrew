/**
 * The fermentation tracker's Add/Edit Reading dialog: its open state, the
 * reading being edited, the form, and saving or deleting a reading.
 *
 * Extracted from `FermentationTracker.vue` (#66). The form's request body is `readingPayload` in
 * `fermentationTracker.ts`.
 */
import { computed, ref, watch, type Ref } from 'vue'
import { ApiError, errorMessageFrom, fieldProblems, saveRefusedAs } from '@/composables/useApi'
import { toLocalInput } from '@/composables/batchAnnotations'
import { useFermentationReadings } from '@/composables/useFermentationReadings'
import { useOneAtATime } from '@/composables/useOneAtATime'
import {
  dateQuestion,
  emptyReadingForm,
  readingFormFrom,
  readingPayload,
  readingProblems,
  type EditableReading,
  type ReadingForm,
  type ReadingProblems,
} from '@/composables/fermentationTracker'
import { useToast } from '@/composables/useToast'
import { errorMessage } from '@/lib/errors'
import { askFirst } from '@/lib/askFirst'
import { tx } from '@/lib/translate'

export interface FermentationReadingFormOptions {
  batchId: () => number | string
  readings: Ref<EditableReading[]>
  feedingDevices: Ref<unknown[]>
  refreshData: () => Promise<void>
  /**
   * A new reading need not name a fermenter even with devices assigned: on
   * the conditioning page the beer is in kegs, and a keg reading belongs to
   * none of the fermenters' devices.
   */
  fermenterOptional?: () => boolean
  /** The first day a reading can be of (`firstReadingDay`), or null. */
  firstDay?: () => string | null
}

export function useFermentationReadingForm(o: FermentationReadingFormOptions) {
  const {
    addReading,
    updateReading,
    deleteReading: deleteOneReading,
  } = useFermentationReadings()

  const { busy: savingReading, once } = useOneAtATime()
  const showReadingDialog = ref(false)
  const editingReading = ref<EditableReading | null>(null)
  const formData = ref<ReadingForm>(emptyReadingForm())
  // What stops the reading from being saved, each beside its own box (#252).
  const problems = ref<ReadingProblems>({})

  // The date asked about, and what is asked (#313). Another date is another
  // question; saving once more with the same one is the answer.
  const offeredTime = ref(formData.value.timestamp)
  const askedTime = ref<string | null>(null)
  const askedText = ref('')
  const askDate = computed(() =>
    askedTime.value === formData.value.timestamp ? askedText.value : ''
  )

  // Only a new reading asks: an edit keeps the fermenter it was filed under.
  const fermenterRequired = computed(
    () =>
      !editingReading.value &&
      o.feedingDevices.value.length > 0 &&
      !(o.fermenterOptional?.() ?? false)
  )

  const resetForm = () => {
    editingReading.value = null
    formData.value = emptyReadingForm()
    offeredTime.value = formData.value.timestamp
    askedTime.value = null
    problems.value = {}
  }

  /**
   * The server's refusal, by box. What it says of something this form has no
   * box for is said for the whole form, with the field's name.
   */
  const refusalProblems = (err: unknown): ReadingProblems => {
    if (!(err instanceof ApiError)) return { form: errorMessage(err, String(err)) }
    const byField = fieldProblems(err.body)
    const boxes = Object.keys(byField)
    return boxes.length && boxes.every((box) => box in formData.value)
      ? byField
      : { form: errorMessageFrom(err.body, tx('Failed to save reading')) }
  }

  const saveReading = once(async () => {
    problems.value = readingProblems(formData.value, editingReading.value, fermenterRequired.value)
    if (Object.keys(problems.value).length) return
    if (!askDate.value) {
      const { timestamp } = formData.value
      const question = dateQuestion(timestamp, offeredTime.value, o.firstDay?.() ?? null)
      if (question) {
        askedTime.value = timestamp
        askedText.value = question
        return
      }
    }

    try {
      const data = readingPayload(formData.value, editingReading.value)
      await (editingReading.value
        ? updateReading(editingReading.value.id, data)
        : addReading(o.batchId(), data))
    } catch (err) {
      // The dialog stays open with what was typed.
      problems.value = refusalProblems(err)
      return
    }

    showReadingDialog.value = false
    resetForm()
    await o.refreshData()
  })

  const editReading = (reading: EditableReading) => {
    editingReading.value = reading
    formData.value = readingFormFrom(reading)
    offeredTime.value = formData.value.timestamp
    problems.value = {}
    showReadingDialog.value = true
  }

  /** A click on a chart point opens the reading behind it (edit, hide, delete). */
  const openReadingById = (readingId: number) => {
    const reading = o.readings.value.find((r) => r.id === readingId)
    if (reading) editReading(reading)
  }

  const deleteReading = async (readingId: number) => {
    const sure = await askFirst({
      title: tx('Delete this reading?'),
      description: tx('It goes from the chart and the table. This cannot be undone.'),
      confirmLabel: tx('Delete reading'),
    })
    if (sure) await deleteNow(readingId)
  }

  const deleteNow = once(async (readingId: number) => {
    try {
      await deleteOneReading(readingId).catch(
        saveRefusedAs(tx('Failed to delete reading'))
      )

      if (editingReading.value?.id === readingId) showReadingDialog.value = false
      await o.refreshData()
    } catch (err) {
      useToast().error(errorMessage(err, tx('Failed to delete reading')))
    }
  })

  watch(showReadingDialog, (newVal) => {
    if (!newVal) {
      resetForm()
    } else if (!editingReading.value) {
      // "Now" is when the dialog opens, not when the form was last reset: the
      // page stays open for days during a fermentation.
      formData.value.timestamp = toLocalInput(Date.now())
      offeredTime.value = formData.value.timestamp
    }
  })

  return {
    savingReading,
    showReadingDialog,
    editingReading,
    formData,
    problems,
    askDate,
    fermenterRequired,
    saveReading,
    editReading,
    openReadingById,
    deleteReading,
    resetForm,
  }
}
