<script setup lang="ts">
/**
 * The boxes of an equipment profile, the same in "New Profile" and "Edit"
 * (#287: Edit had three of them, so a wrong trub loss could never be
 * corrected). The form object is the page's, so the inputs write into it.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Separator } from '@/components/ui/separator'
import { Textarea } from '@/components/ui/textarea'
import EquipmentDeadSpaceNote from '@/components/profiles/equipment/EquipmentDeadSpaceNote.vue'
import type { EquipmentProfileRow } from '@/composables/equipmentProfilePage'

defineProps<{
  form: Partial<EquipmentProfileRow>
  /** Keeps the ids of the two dialogs apart. */
  idPrefix: string
}>()
</script>

<template>
  <div class="grid gap-6">
    <!-- Basic Information -->
    <div class="space-y-4">
      <h3 class="text-lg font-medium flex items-center gap-2">
        <Icon name="lucide:beaker" class="h-5 w-5" />
        Basic Information
      </h3>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <Label :for="`${idPrefix}-name`">Equipment Name</Label>
          <Input
            :id="`${idPrefix}-name`"
            v-model="form.name"
            placeholder="e.g., 65 L all-in-one"
          />
        </div>

        <div>
          <Label :for="`${idPrefix}-version`">Version</Label>
          <!-- A whole number: the API takes an integer, and the old
               "e.g., v1.0" placeholder invited a 422 (#626). -->
          <Input
            :id="`${idPrefix}-version`"
            v-model.number="form.version"
            type="number"
            inputmode="numeric"
            min="1"
            step="1"
            placeholder="e.g., 1"
          />
        </div>
      </div>

      <div>
        <!-- Saved as the profile's notes: there is no separate
             description field, and a "description" key was dropped
             unsaved (now a 422, #430). -->
        <Label :for="`${idPrefix}-notes`">Description</Label>
        <Textarea
          :id="`${idPrefix}-notes`"
          v-model="form.notes"
          placeholder="Brief description of this equipment setup"
          rows="3"
        />
      </div>
    </div>

    <Separator />

    <!-- Volume Management -->
    <div class="space-y-4">
      <h3 class="text-lg font-medium flex items-center gap-2">
        <Icon name="lucide:flask-conical" class="h-5 w-5" />
        Volume Management
      </h3>

      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <!--
          Capacity, not batch size (#451). The form used to ask for a
          batch size and a boil size here, which is why this page had
          40 copies of 5 pots: both belong to the recipe.
        -->
        <div>
          <Label :for="`${idPrefix}-max-volume`">Holds up to (L)</Label>
          <Input
            :id="`${idPrefix}-max-volume`"
            v-model.number="form.max_volume"
            type="number"
            step="0.1"
            placeholder="e.g. 70"
          />
          <p class="text-xs text-muted-foreground mt-1">
            How much the vessel holds. Leave it empty if you do not
            know -- the batch size you brew is set on the recipe.
          </p>
        </div>

        <div>
          <Label :for="`${idPrefix}-tun-volume`">Tun Volume (L)</Label>
          <Input
            :id="`${idPrefix}-tun-volume`"
            v-model.number="form.tun_volume"
            type="number"
            step="0.1"
          />
        </div>
      </div>
    </div>

    <Separator />

    <!-- Loss Calculations -->
    <div class="space-y-4">
      <h3 class="text-lg font-medium flex items-center gap-2">
        <Icon name="lucide:droplets" class="h-5 w-5" />
        Loss Calculations
      </h3>

      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <div>
          <Label :for="`${idPrefix}-trub-loss`">Trub/Chiller Loss (L)</Label>
          <Input
            :id="`${idPrefix}-trub-loss`"
            v-model.number="form.trub_chiller_loss"
            type="number"
            step="0.1"
          />
        </div>

        <div>
          <Label :for="`${idPrefix}-mash-tun-loss`">Water left behind in the mash tun (L)</Label>
          <Input
            :id="`${idPrefix}-mash-tun-loss`"
            v-model.number="form.mash_tun_loss"
            type="number"
            min="0"
            step="0.1"
          />
          <p class="text-xs text-muted-foreground mt-1">
            The water that never reaches the kettle. On an all-in-one kettle with
            a malt pipe usually 0. Planning adds it to the water, until your brew
            days have measured the loss in the mash.
          </p>
          <EquipmentDeadSpaceNote :equipment="form" class="mt-1" />
        </div>

        <div>
          <Label :for="`${idPrefix}-evap-rate`">Evaporation Rate (%/hr)</Label>
          <Input
            :id="`${idPrefix}-evap-rate`"
            v-model.number="form.evap_rate"
            type="number"
            step="0.1"
          />
        </div>
      </div>
    </div>
  </div>
</template>
