/**
 * The packaging sheet's state and its two calls (#66: split out of
 * `components/batch/BatchPackagingSheet.vue`, whose header has the why).
 *
 * Everything the sheet remembers lives here, in the sheet's own setup, so the
 * field groups under `components/batch/packaging/` hold no state of their own
 * and a carbonation branch can come and go without losing what was typed.
 *
 *  - pre-fill from the batch on every open (`packagingFormFromBatch`);
 *  - the ready-to-drink suggestion, which follows the packaging date and the
 *    method until the brewer edits the date himself;
 *  - the live CO2 line (`usePackagingCo2`), asked for on every open;
 *  - the save's warnings, said before it (`usePackagingCheck`);
 *  - cancel and save (`POST /batches/{id}/package` through `useBatches`);
 *  - the batch as another device leaves it while the sheet is open (#235): the
 *    save sends what the sheet was filled from (`base`), the server refuses to
 *    replace a figure it has a newer one of, and the newer ones come into the
 *    boxes nobody touched.
 */
import { computed, nextTick, reactive, ref, watch } from 'vue'
// Imported rather than left to Nuxt's auto-import, matching `pages/tools.vue`:
// it keeps the sheet mountable in vitest, where there is no auto-import
// transform.
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import { usePackagingCo2 } from '@/composables/usePackagingCo2'
import { usePackagingCheck } from '@/composables/usePackagingCheck'
import type { BatchPackageResult } from '@/composables/useBatches'
import {
  packagingApplyPreset,
  packagingBase,
  emptyPackagingForm,
  emptyPackagingRaw,
  packagingFormFromBatch,
  packagingKegsTotal,
  packagingNewerText,
  packagingPayload,
  packagingReadyHint,
  packagingSuggestedReadyDate,
  packagingToday,
  packagingTotalFromKegs,
  type PackagingBatch,
  type PackagingKegRow,
  type PackagingPreset,
} from '@/composables/packagingSheet'
import { changedElsewhereText, sameValue, takeNewer } from '@/lib/changes'
import { tx } from '@/lib/translate'
import { fromServer } from '@/lib/translateServer'

export interface PackagingSheetEmit {
  (e: 'update:open', value: boolean): void
  (e: 'packaged', result: BatchPackageResult): void
}

export function usePackagingSheet(
  props: {
    readonly open: boolean
    readonly batch: PackagingBatch
    /** "Kegs" or "Bottles" from the conditioning page's prompt. */
    readonly preset?: PackagingPreset | null
    /** The batch is conditioning already: the save records, it does not move. */
    readonly recordOnly?: boolean
  },
  emit: PackagingSheetEmit
) {
  const { packageBatch, fetchPackageDefaults, reloadOne } = useBatches()
  const toast = useToast()

  const form = reactive(emptyPackagingForm())
  const raw = reactive(emptyPackagingRaw())
  // The kegs, one by one (`batch_kegs`): empty for a record that is one total.
  const kegs = reactive<PackagingKegRow[]>([])

  const saving = ref(false)
  const saveError = ref<string | null>(null)

  // ── Ready-to-drink suggestion ─────────────────────────────────────────────

  /**
   * Whether the brewer has edited the ready-to-drink date himself.
   *
   * Until he has, it follows the suggested offset as the packaging date and the
   * carbonation method change. Once he has touched it, it is his -- the
   * suggestion is a suggestion, and overwriting what he typed is the same class
   * of bug as the calendar inventing dates (design note 4.2).
   */
  const readyDateTouched = ref(false)
  let readyDateTyped = false

  /**
   * Whether the date on the record is one he chose. The one HoppyBrew suggested
   * for the packaging date on the record is not: it follows when that date is
   * corrected (#243). A record saved with the date left empty is his too (#285).
   */
  function readyDateIsHis() {
    const recorded = packagingFormFromBatch(props.batch, '').form
    return recorded.ready_to_drink_date !== packagingSuggestedReadyDate(readyDays.value, recorded)
  }

  /** The brewer typed or picked a ready-to-drink date himself. */
  function touchReadyDate() {
    readyDateTouched.value = true
    readyDateTyped = true
  }

  const readyDays = ref<Record<string, number | null>>({})

  async function loadReadyDays() {
    const defaults = await fetchPackageDefaults()
    if (defaults?.ready_to_drink_days) {
      readyDays.value = defaults.ready_to_drink_days
      if (!readyDateTyped) readyDateTouched.value = readyDateIsHis()
      applyReadySuggestion()
    }
  }

  const suggestedReadyDate = computed(() =>
    packagingSuggestedReadyDate(readyDays.value, form)
  )

  function applyReadySuggestion() {
    if (readyDateTouched.value) return
    // No suggestion clears the one before it: "Not carbonated" has no wait (#175).
    form.ready_to_drink_date = suggestedReadyDate.value || ''
  }

  const readyDateHint = computed(() =>
    packagingReadyHint(readyDays.value, form.carbonation_method, readyDateTouched.value, form.package_type)
  )

  watch(
    () => [form.packaging_date, form.carbonation_method],
    () => applyReadySuggestion()
  )

  // ── The kegs' total ───────────────────────────────────────────────────────

  /**
   * A kegged batch that lists its kegs has no total of its own: the packaged
   * volume is their sum, shown in the (then read-only) volume box so the
   * priming and CO2 figures that read it keep working. Taking the last keg
   * away leaves the figure in the box, his to edit again.
   */
  watch(
    () => [form.package_type, kegs.map((keg) => keg.volume_l)],
    () => {
      if (!packagingTotalFromKegs(form.package_type, kegs)) return
      raw.packaged_volume_l = packagingKegsTotal(kegs) ?? ''
    },
    { deep: true }
  )

  // ── The live CO2-volumes line ─────────────────────────────────────────────

  const { co2Volumes, co2Error, co2Loading, resetCo2, stopCo2, requestCo2OnOpen } =
    usePackagingCo2(form, raw)

  const { fermentation, askAgain, fermentationWarning, carbonationWarning, fermentationPressure, startCheck, stopCheck } =
    usePackagingCheck(
      () => props.batch?.id,
      () => packagingPayload(form, raw, kegs),
      () => !!props.recordOnly
    )

  // Beer under pressure holds more CO2, so its sugar must be less: what the
  // readings or the plan say goes into the empty box, once, his to change.
  watch(fermentationPressure, (psi) => {
    if (psi !== null && raw.priming_pressure_psi === '') raw.priming_pressure_psi = psi
  })

  // ── Pre-fill ──────────────────────────────────────────────────────────────

  /** The batch the boxes were filled from. */
  let loaded: PackagingBatch = null

  /** The boxes as the batch fills them. */
  function boxesFor(batch: PackagingBatch) {
    const filled = packagingFormFromBatch(batch, packagingToday())
    packagingApplyPreset(filled.form, props.preset)
    return filled
  }

  function prefill() {
    loaded = props.batch
    const filled = boxesFor(loaded)
    Object.assign(form, filled.form)
    Object.assign(raw, filled.raw)
    kegs.splice(0, kegs.length, ...filled.kegs)

    readyDateTyped = false
    readyDateTouched.value = readyDateIsHis()
    saveError.value = null
    resetCo2()
    applyReadySuggestion()
    requestCo2OnOpen()
    startCheck()
  }

  /**
   * The batch changed while the sheet is open. Whether there was anything
   * newer in it; what was typed here stays, and is named with the newer figure.
   */
  function follow(batch: PackagingBatch): boolean {
    const before = boxesFor(loaded)
    const now = boxesFor(batch)
    loaded = batch
    if (sameValue(before, now)) return false
    // The kegs are one list: taken whole, or not at all. The volume is theirs.
    const box = { ...form, ...raw, kegs: kegs.map((keg) => ({ ...keg })) }
    if (packagingTotalFromKegs(form.package_type, kegs)) now.raw.packaged_volume_l = before.raw.packaged_volume_l
    // A date the sheet suggested was not typed.
    const readyIsHis = readyDateTouched.value && form.ready_to_drink_date !== before.form.ready_to_drink_date
    if (!readyIsHis) box.ready_to_drink_date = before.form.ready_to_drink_date
    const both = takeNewer(
      box,
      { ...before.form, ...before.raw, kegs: before.kegs },
      { ...now.form, ...now.raw, kegs: now.kegs }
    )
    for (const key of Object.keys(raw) as (keyof typeof raw)[]) raw[key] = box[key]
    if (!sameValue(box.kegs, kegs)) kegs.splice(0, kegs.length, ...box.kegs)
    const { packaging_date, package_type, carbonation_method, priming_sugar_type } = box
    Object.assign(form, { packaging_date, package_type, carbonation_method, priming_sugar_type })
    if (!readyIsHis) {
      form.ready_to_drink_date = box.ready_to_drink_date
      readyDateTouched.value = readyDateIsHis()
      applyReadySuggestion()
    }
    if (both.length) saveError.value = changedElsewhereText(both.map((key) => packagingNewerText(key, batch)))
    return true
  }

  // ── Open, cancel, save ────────────────────────────────────────────────────

  watch(
    () => props.open,
    (isOpen) => {
      if (isOpen) {
        prefill()
        // The page may have been open for hours: look for newer figures.
        if (props.batch?.id != null) reloadOne(String(props.batch.id), { onlyNewer: true })
        if (!Object.keys(readyDays.value).length) loadReadyDays()
      } else {
        // Closed by the parent too, not only through Cancel -- as after a
        // save. Nothing asked for before the close may land afterwards (#587).
        stopCo2()
        stopCheck()
      }
    },
    { immediate: true }
  )

  watch(
    () => props.batch,
    (batch) => {
      if (props.open && !saving.value && batch !== loaded) follow(batch)
    }
  )

  function onOpenChange(value: boolean) {
    if (!value) cancel()
  }

  /** Close without writing anything: status and record both untouched. */
  function cancel() {
    stopCo2()
    stopCheck()
    emit('update:open', false)
  }

  async function save() {
    if (saving.value) return
    saving.value = true
    saveError.value = null

    const id = String(props.batch?.id)
    const payload = packagingPayload(form, raw, kegs, loaded)
    const { data, error } = await packageBatch(id, { ...payload, base: packagingBase(loaded, payload) })

    if (error.value) {
      // Refused because the batch changed? Then show what it has now.
      await reloadOne(id, { onlyNewer: true })
      await nextTick()
      saving.value = false
      if (props.batch !== loaded && follow(props.batch)) {
        saveError.value ??= tx('The batch was changed on another device after you opened this. The newer figures are in the boxes now: look at them and save again.')
        return
      }
      // The sheet stays open with everything still typed in, and the server's
      // own sentence is shown -- already unwrapped from FastAPI's `detail`
      // array by `errorMessageFrom`, so a refused value reads as a sentence
      // rather than "[object Object]".
      saveError.value = error.value
      return
    }

    saving.value = false
    const result = data.value
    if (!result) return

    toast.success(tx('Packaging recorded. This batch is conditioning.'))
    // Soft warnings are the server telling the brewer something about the record
    // it just accepted -- a missing FG, a packaging date before the brew date.
    // They are not refusals and they are not noise; swallowing them would hide
    // the only notice he gets.
    for (const warning of result.warnings ?? []) {
      toast.warning(fromServer(warning), { title: tx('Recorded, with a note') })
    }
    // Packaging takes the batch's hydrometers off it (the beer has left the
    // fermenter they measure); say which, so a device that is now reporting
    // nowhere is not a surprise.
    const unassigned = result.unassigned_devices ?? []
    if (unassigned.length) {
      toast.info(tx('No longer assigned to this batch: {0}.', [unassigned.join(', ')]), {
        title: tx('Devices unassigned'),
      })
    }

    emit('update:open', false)
    emit('packaged', result)
  }

  return {
    form,
    raw,
    kegs,
    saving,
    saveError,
    readyDateTouched,
    touchReadyDate,
    readyDateHint,
    co2Volumes,
    co2Error,
    co2Loading,
    fermentation,
    askAgain,
    fermentationWarning,
    carbonationWarning,
    fermentationPressure,
    onOpenChange,
    cancel,
    save,
  }
}
