<template>
  <!--
    Full screen and scrollable on a phone, a normal centred dialog from `sm`
    up. The class string is the one the device settings established in
    `pages/settings.vue` (#303), reused verbatim rather than reinvented.

    This is the form the design note warned about: roughly a dozen inputs,
    which at 390x844 is taller than the viewport. That is the failure the device
    form hit, where Cancel and Create ended up below the fold with no way to reach
    them -- so the action bar below is sticky inside this scroll container and
    is on screen at every scroll position.
  -->
  <AlertDialog :open="open" @update:open="onOpenChange">
    <!--
      No test id here: `AlertDialogContent`'s template root is the portal, so
      an attribute put on the component never reaches the DOM. Radix puts
      `role="alertdialog"` on the element that actually scrolls, and that is
      what the preview script drives.
    -->
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none pb-0
             sm:h-auto sm:max-h-[90dvh] sm:max-w-xl sm:rounded-lg sm:pb-6"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>{{ recordOnly ? 'How did you package it?' : 'Keg or bottle it' }}</AlertDialogTitle>
        <AlertDialogDescription data-testid="packaging-sheet-description">
          {{
            recordOnly
              ? `Record how this ${noun} was kegged or bottled. The batch stays in conditioning.`
              : 'Record how you kegged or bottled it, and HoppyBrew moves the batch into conditioning.'
          }}
          Only the date and what you packaged into are required -- leave
          anything you did not measure empty.
        </AlertDialogDescription>
        <!-- POST /batches/{id}/package unassigns them (the beer is out of the
             fermenter they measure); said before the save, not only after. -->
        <p class="text-xs text-muted-foreground" data-testid="packaging-devices-note">
          Hydrometers assigned to this batch (an iSpindel, say) are unassigned
          when you save, so they stop adding readings to it.
        </p>
      </AlertDialogHeader>

      <div class="space-y-5 py-4">
        <!-- It may not have finished fermenting: said first, never in the way. -->
        <div
          v-if="fermentationWarning"
          class="space-y-3 rounded-md border border-warn/40 bg-warn/10 p-3 text-sm text-foreground"
        >
          <p class="flex items-start gap-2" role="alert" data-testid="packaging-fermentation-warning">
            <Icon name="mdi:alert" class="mt-0.5 h-4 w-4 shrink-0" />
            <span>{{ fermentationWarning }}</span>
          </p>
          <HighFinalGravity
            v-if="fermentation?.warning && batch.id != null"
            :batch-id="batch.id"
            :state="fermentation"
            :bottled="recordOnly"
            @changed="askAgain"
          />
        </div>
        <PackagingBasicsFields :form="form" :raw="raw" :kegs="kegs" :abv-note="abvNote" />
        <!-- A cider that was back-sweetened: its final ABV, and the warning. -->
        <PackagingFinishingNote :finishing="batch.finishing" :raw="raw" :measured-og="batch.measured_og" />

        <PackagingCarbonationFields
          :form="form"
          :raw="raw"
          :co2-volumes="co2Volumes"
          :co2-error="co2Error"
          :co2-loading="co2Loading"
          :carbonation-warning="carbonationWarning"
          :fermentation-pressure="fermentationPressure"
          :priming-warning="batch.finishing?.priming_warning"
        />

        <PackagingReadyFields
          :form="form"
          :ready-date-hint="readyDateHint"
          @touch-ready-date="touchReadyDate"
        />
      </div>

      <PackagingActions
        :saving="saving"
        :save-error="saveError"
        @cancel="cancel"
        @save="save"
      />
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * The packaging sheet (T7b2, design note sections 4.3 and 5).
 *
 * Kegging or bottling is the step from fermentation into conditioning
 * (2.3.0). From the fermentation page ("Keg or bottle it") saving here makes
 * that move: `POST /batches/{id}/package` writes the fields, makes the
 * validated transition, logs the history row and points the `keg_day` and
 * `ready` milestone tasks at the new dates in one transaction. From the
 * conditioning page (`recordOnly`, the "How did you package it?" prompt) the
 * same call writes the record and leaves the status alone; `preset` is the
 * "Kegs" or "Bottles" the brewer picked there.
 *
 * Two things about this form are deliberate and easy to undo by accident:
 *
 *  1. **It pre-fills from the batch.** The endpoint assigns all fourteen
 *     packaging columns from the request, so a field this sheet does not send
 *     is stored as null. A batch can already carry a packaging record from
 *     the 0065 backfill (a date, priming, an ABV); opening a blank
 *     sheet on it and saving would erase exactly that. So every field starts
 *     at what is already recorded, and only the packaging date falls back to
 *     today.
 *
 *  2. **It does not pre-validate the two required fields.** An empty
 *     "Packaged into" goes to the server and comes back a 422, which is shown
 *     here verbatim. One definition of what is required, and it lives in the
 *     schema -- not two that can disagree.
 *
 * Split into field groups under `components/batch/packaging/` (#66). The
 * groups hold no state: the form, the CO2 line and the save all live in
 * `usePackagingSheet` (rules in `composables/packagingSheet.ts`), called
 * here, so a carbonation branch can be swapped out without losing anything.
 */
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import HighFinalGravity from '@/components/batch/fermentation/HighFinalGravity.vue'
import PackagingBasicsFields from '@/components/batch/packaging/PackagingBasicsFields.vue'
import PackagingFinishingNote from '@/components/batch/packaging/PackagingFinishingNote.vue'
import PackagingCarbonationFields from '@/components/batch/packaging/PackagingCarbonationFields.vue'
import PackagingReadyFields from '@/components/batch/packaging/PackagingReadyFields.vue'
import PackagingActions from '@/components/batch/packaging/PackagingActions.vue'
import { computed } from 'vue'
// Imported rather than left to Nuxt's auto-import, matching `pages/tools.vue`:
// it keeps the component mountable in vitest, where there is no auto-import
// transform.
import { useOpenSheet } from '@/composables/openSheets'
import { usePackagingSheet } from '@/composables/usePackagingSheet'
import type { Batch, BatchPackageResult } from '@/composables/useBatches'
import type { PackagingPreset } from '@/composables/packagingSheet'
import { useBeverageNoun } from '@/composables/useBeverageNoun'
import { fromServer } from '@/lib/translateServer'

// What the batch on screen makes, for the sentences below: "beer", "cider".
const { noun } = useBeverageNoun()

const props = defineProps<{
  open: boolean
  batch: Batch
  /** The batch is already conditioning: the save records, it does not move. */
  recordOnly?: boolean
  /** "Kegs" or "Bottles" from the prompt, for a record that has none. */
  preset?: PackagingPreset | null
}>()
useOpenSheet(() => props.open)

const emit = defineEmits<{
  'update:open': [value: boolean]
  packaged: [result: BatchPackageResult]
}>()

const {
  form,
  raw,
  kegs,
  saving,
  saveError,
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
} = usePackagingSheet(props, emit)

/** With no ABV stored yet, what the one of this save does with sugar that went in after the boil. */
const abvNote = computed(() => {
  if (props.batch.measured_abv != null) return null
  const note = props.batch.as_brewed?.figures.find((figure) => figure.key === 'abv')?.note
  return note ? fromServer(note) : null
})
</script>
