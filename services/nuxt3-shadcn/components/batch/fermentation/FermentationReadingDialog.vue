<script setup lang="ts">
/**
 * The tracker's Add/Edit Reading dialog.
 *
 * Extracted from FermentationTracker.vue (#66). The open state and the form
 * belong to `useFermentationReadingForm` in the tracker and come in as
 * `v-model:open` and `v-model:form`; the boxes edit the form in place, as
 * before. Save and Delete are events.
 */
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import PressureInput from '@/components/PressureInput.vue'
import { Textarea } from '@/components/ui/textarea'
import type { EditableReading, ReadingForm, ReadingProblems } from '@/composables/fermentationTracker'
import type { FermentationReading } from '@/composables/useFermentationReadings'
import type { Device } from '@/composables/useDevices'

const props = withDefaults(
  defineProps<{
    /** The reading being edited, or null for a new one. */
    editingReading: (EditableReading & Pick<FermentationReading, 'raw'>) | null
    /** A new reading has to name its fermenter. */
    fermenterRequired: boolean
    feedingDevices: Device[]
    /** The reading is still being saved or deleted. */
    busy?: boolean
    /**
     * Which page asks. On the conditioning and packaged pages the beer is in
     * kegs: the reading is a temperature off the controller and a pressure
     * off the regulator, so those two come first. Gravity and pH are tucked
     * away behind "Gravity or pH" until asked for (or until the reading
     * being edited has one).
     */
    phase?: 'fermentation' | 'conditioning'
    /**
     * The beer is in bottles, or in a keg with priming sugar: there is no
     * regulator to read, so the reading is the temperature it is kept at.
     */
    bottles?: boolean
    /** What stopped the reading from being saved, said beside its box. */
    problems?: ReadingProblems
    /** A date to make sure of: Save asks, and saves with it when pressed again. */
    askDate?: string
  }>(),
  { phase: 'fermentation', bottles: false, problems: () => ({}), askDate: '' }
)

const keg = computed(() => props.phase === 'conditioning')

const open = defineModel<boolean>('open', { required: true })
const formData = defineModel<ReadingForm>('form', { required: true })

const emit = defineEmits<{
  save: []
  delete: [readingId: number]
}>()

// The conditioning page: gravity and pH stay folded away unless there is
// one to show. Decided each time the dialog opens.
const showMore = ref(false)
watch(open, (isOpen) => {
  if (isOpen) showMore.value = formData.value.gravity !== '' || formData.value.ph !== ''
})
const tucked = computed(() => keg.value && !showMore.value)
// A box with something wrong in it is not left folded away.
watch(
  () => props.problems,
  (now) => {
    if (now.gravity || now.ph) showMore.value = true
  }
)
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle
          >{{ editingReading ? 'Edit' : 'Add' }} Reading</DialogTitle
        >
        <DialogDescription data-testid="reading-dialog-description">{{
          bottles
            ? 'The temperature where it is kept.'
            : keg
              ? 'Temperature from your controller, pressure from the regulator; gravity is optional.'
              : 'Record fermentation measurements'
        }}</DialogDescription>
      </DialogHeader>

      <!-- A column, so the keg page can put temperature and pressure first
           (`order-*`) without a second copy of every box. -->
      <div class="flex flex-col gap-4">
        <!-- With a device in each fermenter, a hand reading (pH, a hydrometer
             check) has to say which vessel it came from, or it lands on a
             "Manual" line belonging to neither. The device stands in for the
             vessel until there is a proper fermenter model. -->
        <div v-if="fermenterRequired">
          <label for="reading-fermenter" class="text-sm font-medium">Fermenter</label>
          <select
            id="reading-fermenter"
            v-model="formData.device_id"
            required
            :aria-invalid="!!problems.device_id"
            :aria-describedby="problems.device_id ? 'reading-device_id-problem' : undefined"
            class="flex h-10 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            <option value="" disabled>Choose the fermenter</option>
            <option
              v-for="device in feedingDevices"
              :key="device.id"
              :value="String(device.id)"
            >
              {{ device.name }}
            </option>
          </select>
          <p v-if="problems.device_id" id="reading-device_id-problem" class="mt-1 text-sm text-destructive" role="alert">{{ problems.device_id }}</p>
        </div>
        <div>
          <label for="reading-time" class="text-sm font-medium">Reading Date & Time</label>
          <Input
            id="reading-time"
            v-model="formData.timestamp"
            type="datetime-local"
            :aria-invalid="!!problems.timestamp"
            :aria-describedby="problems.timestamp ? 'reading-timestamp-problem' : undefined"
          />
          <p v-if="problems.timestamp" id="reading-timestamp-problem" class="mt-1 text-sm text-destructive" role="alert">{{ problems.timestamp }}</p>
          <p
            v-else-if="askDate"
            class="mt-2 rounded-md border border-warn/40 bg-warn/10 p-2 text-sm text-foreground"
            role="alert"
            data-testid="reading-ask-date"
          >
            {{ askDate }}
          </p>
        </div>
        <button
          v-if="tucked"
          type="button"
          class="order-3 self-start text-sm text-muted-foreground underline pointer-coarse:min-h-10"
          data-testid="reading-more"
          @click="showMore = true"
        >
          Add a gravity or pH
        </button>
        <div v-show="!tucked" :class="keg ? 'order-3' : ''" data-testid="reading-gravity-box">
          <label for="reading-gravity" class="text-sm font-medium">{{ keg ? 'Gravity (SG, optional)' : 'Gravity (SG)' }}</label>
          <Input
            id="reading-gravity"
            v-model="formData.gravity"
            type="number"
            gravity
            step="0.001"
            placeholder="1.020"
            :aria-invalid="!!problems.gravity"
            :aria-describedby="problems.gravity ? 'reading-gravity-problem' : undefined"
          />
          <p v-if="problems.gravity" id="reading-gravity-problem" class="mt-1 text-sm text-destructive" role="alert">{{ problems.gravity }}</p>
        </div>
        <div :class="keg ? 'order-1' : ''">
          <label for="reading-temperature" class="text-sm font-medium">Temperature (°C)</label>
          <Input
            id="reading-temperature"
            v-model="formData.temperature"
            type="number"
            step="0.1"
            placeholder="20.5"
            :aria-invalid="!!problems.temperature"
            :aria-describedby="problems.temperature ? 'reading-temperature-problem' : undefined"
          />
          <p v-if="problems.temperature" id="reading-temperature-problem" class="mt-1 text-sm text-destructive" role="alert">{{ problems.temperature }}</p>
        </div>
        <div v-show="!tucked" :class="keg ? 'order-3' : ''">
          <label for="reading-ph" class="text-sm font-medium">pH (optional)</label>
          <Input
            id="reading-ph"
            v-model="formData.ph"
            type="number"
            step="0.1"
            placeholder="5.4"
            :aria-invalid="!!problems.ph"
            :aria-describedby="problems.ph ? 'reading-ph-problem' : undefined"
          />
          <p v-if="problems.ph" id="reading-ph-problem" class="mt-1 text-sm text-destructive" role="alert">{{ problems.ph }}</p>
        </div>
        <!-- The spunding valve's gauge, read by hand (0074). Stored in bar,
             like most such gauges; typed in psi or bar, whichever the
             gauge in hand reads, with the other unit shown under the box. -->
        <div v-if="!bottles" :class="keg ? 'order-2' : ''">
          <label for="reading-pressure" class="text-sm font-medium">{{
            keg ? 'Pressure on the regulator (optional)' : 'Pressure (optional)'
          }}</label>
          <PressureInput
            id="reading-pressure"
            :model-value="formData.pressure_bar"
            stored-unit="bar"
            data-testid="reading-pressure"
            :placeholder="0.7"
            :aria-invalid="!!problems.pressure_bar"
            :aria-describedby="problems.pressure_bar ? 'reading-pressure_bar-problem' : undefined"
            @update:model-value="(v) => (formData.pressure_bar = v == null ? '' : String(v))"
          />
          <p v-if="problems.pressure_bar" id="reading-pressure_bar-problem" class="mt-1 text-sm text-destructive" role="alert">{{ problems.pressure_bar }}</p>
        </div>
        <div :class="keg ? 'order-3' : ''">
          <label for="reading-notes" class="text-sm font-medium">Notes (optional)</label>
          <Textarea
            id="reading-notes"
            v-model="formData.notes"
            placeholder="Additional notes about this reading..."
            :aria-invalid="!!problems.notes"
            :aria-describedby="problems.notes ? 'reading-notes-problem' : undefined"
          />
          <p v-if="problems.notes" id="reading-notes-problem" class="mt-1 text-sm text-destructive" role="alert">{{ problems.notes }}</p>
        </div>
        <!-- The reversible fix for a reading taken while the iSpindel was
             being handled (0075): it stays here and in All readings. -->
        <label
          v-if="editingReading"
          class="flex items-center gap-2 text-sm"
          :class="keg ? 'order-3' : ''"
        >
          <input
            v-model="formData.excluded"
            type="checkbox"
            data-testid="reading-excluded"
          />
          Hide from the chart (kept, can be shown again)
        </label>
        <p
          v-if="editingReading?.raw?.angle != null"
          class="text-xs text-muted-foreground"
          :class="keg ? 'order-3' : ''"
        >
          Sent by the device: tilt {{ Number(editingReading.raw.angle).toFixed(1) }}°<span
            v-if="editingReading.raw.gravity_received != null"
          >, gravity {{ editingReading.raw.gravity_received }}
            {{ editingReading.raw.gravity_unit || '' }}</span
          >.
        </p>
      </div>

      <p
        v-if="problems.form"
        class="text-sm text-destructive"
        role="alert"
        data-testid="reading-problem"
      >
        {{ problems.form }}
      </p>

      <DialogFooter class="gap-2 sm:justify-between">
        <Button
          v-if="editingReading"
          variant="destructive"
          data-testid="reading-delete"
          :disabled="busy"
          @click="emit('delete', editingReading.id)"
        >
          <Icon name="mdi:delete" class="mr-2 h-4 w-4" />
          Delete
        </Button>
        <div class="flex gap-2">
          <Button variant="outline" @click="open = false"
            >Cancel</Button
          >
          <Button data-testid="reading-save" :disabled="busy" @click="emit('save')">{{
            askDate ? 'Save with this date' : editingReading ? 'Update' : 'Save'
          }}</Button>
        </div>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
