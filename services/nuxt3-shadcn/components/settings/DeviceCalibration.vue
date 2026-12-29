<template>
  <div class="mt-3 rounded-md border p-3 text-sm space-y-3" data-testid="device-calibration">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <span class="font-medium">Calibration</span>
      <span class="text-xs text-muted-foreground" data-testid="calibration-summary">
        {{ summary }}
      </span>
    </div>

    <p v-if="loading" class="text-xs text-muted-foreground">Loading…</p>
    <template v-else-if="state">
      <p class="text-xs text-muted-foreground">
        {{ polynomialLabel }}
        <span class="font-mono">{{ state.device_polynomial }}</span>
      </p>

      <div v-if="state.fit" class="space-y-2">
        <p class="font-mono text-xs break-all" data-testid="calibration-formula">
          {{ state.fit.formula }}
        </p>
        <table class="w-full text-xs">
          <thead class="text-muted-foreground">
            <tr>
              <th class="text-left font-normal">Tilt</th>
              <th class="text-left font-normal">Known</th>
              <th class="text-left font-normal">Fit gives</th>
              <th class="text-left font-normal">Off by</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(point, index) in state.fit.points"
              :key="index"
              data-testid="calibration-point"
            >
              <td>{{ point.angle.toFixed(2) }}°</td>
              <td>{{ point.gravity_sg.toFixed(3) }}</td>
              <td>{{ point.predicted_sg != null ? point.predicted_sg.toFixed(3) : '–' }}</td>
              <td>{{ residualLabel(point.residual_sg) }}</td>
              <td class="text-right">
                <button
                  type="button"
                  class="text-destructive hover:underline disabled:opacity-50"
                  :disabled="busy"
                  :aria-label="`Remove the point at ${point.angle.toFixed(2)} degrees`"
                  @click="removePoint(index)"
                >
                  Remove
                </button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="fitWarning" class="text-xs text-warn" data-testid="calibration-warning">{{ fitWarning }}</p>
        <p v-if="outside" class="text-xs text-warn" data-testid="calibration-outside">{{ outside }}</p>
      </div>

      <!-- One known gravity is all a brewer usually has: the hydrometer
           reading of the wort the sensor is floating in. Leave the tilt empty
           to use the device's newest reading. -->
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <div class="space-y-1">
          <Label :for="`cal-sg-${deviceId}`" class="text-xs">Known gravity (SG)</Label>
          <Input
            :id="`cal-sg-${deviceId}`"
            v-model="newGravity"
            inputmode="decimal"
            placeholder="1.060"
            class="h-9"
            data-testid="calibration-gravity"
          />
        </div>
        <div class="space-y-1">
          <Label :for="`cal-tilt-${deviceId}`" class="text-xs">Tilt (°)</Label>
          <Input
            :id="`cal-tilt-${deviceId}`"
            v-model="newTilt"
            inputmode="decimal"
            placeholder="latest reading"
            class="h-9"
            data-testid="calibration-tilt"
          />
        </div>
        <Button
          size="sm"
          class="col-span-2 sm:col-span-1 h-9"
          :disabled="busy || !newGravity.trim()"
          data-testid="calibration-add"
          @click="addPoint"
        >
          Add point
        </Button>
      </div>

      <p v-if="latestTilt" class="text-xs text-muted-foreground" data-testid="calibration-latest">{{ latestTilt }}</p>

      <!-- Shown without a fit too: after "Remove calibration" this is how the
           stored readings go back to what the device sent. -->
      <div class="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="outline"
          :disabled="busy"
          data-testid="calibration-apply"
          @click="applyToReadings"
        >
          {{ applyLabel }}
        </Button>
        <Button
          v-if="state.fit"
          size="sm"
          variant="ghost"
          :disabled="busy"
          data-testid="calibration-clear"
          @click="removeCalibration"
        >
          Remove calibration
        </Button>
      </div>
    </template>

    <p v-if="message" class="text-xs text-good" data-testid="calibration-message">{{ message }}</p>
    <p v-if="error" class="text-xs text-destructive" data-testid="calibration-error">{{ error }}</p>
  </div>
</template>

<script setup lang="ts">
/**
 * HoppyBrew's own calibration of one iSpindel, from tilt.
 *
 * The case behind it: two iSpindels floated in 1.060 wort and read 1.078
 * and 1.080 on the firmware's default polynomial. Recalibrating on the device
 * would have meant opening the fermenters, so HoppyBrew fits the tilt it
 * already stores instead. One point scales the device's polynomial and is sure
 * only near that gravity (#334); two draw a line; three or more fit a curve, or a line where the curve would fall
 * in between (backend:
 * `modules/ispindel_calibration.py`).
 *
 * Saving a point changes only new readings. "Recalculate" rewrites the stored
 * ones from their tilt; removing the calibration and recalculating puts them
 * back to what the device sent. On no batch that is all of them, and it asks.
 */
import { computed, onMounted, ref } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { onRefused, refusalText } from '@/composables/useApi'
import { useDevices } from '@/composables/useDevices'
import type { CalibrationState } from '@/composables/useDevices'
import { askFirst } from '@/lib/askFirst'
import { formatDateTime } from '@/lib/dates'
import { gravityOf } from '@/lib/numberBox'
import { tx } from '@/lib/translate'
import { plural } from '@/lib/plural'

const props = defineProps<{
  deviceId: number
  /** The batch the device reports into; "Recalculate" is limited to it. */
  batchId?: number | null
}>()

const { getCalibration, saveCalibration, clearCalibration, applyCalibration } =
  useDevices()

const loading = ref(true)
const busy = ref(false)
const state = ref<CalibrationState | null>(null)
const newGravity = ref('')
const newTilt = ref('')
const message = ref('')
const error = ref('')

const METHOD_LABELS: Record<string, string> = {
  scaled: tx('the formula below, adjusted to 1 point'),
  offset: tx('the formula below, adjusted to 1 point'),
}

/** HoppyBrew seldom knows the device's own formula: an iSpindel does not send it. */
const polynomialLabel = computed(() => {
  const unit = state.value?.device_polynomial_unit === 'plato' ? 'Plato' : 'SG'
  return state.value?.device_polynomial_known === false
    ? tx('The standard iSpindel formula ({0}). Yours may have another, which it does not send:', [unit])
    : tx('Device polynomial ({0}):', [unit])
})

const fitWarning = computed(() => {
  const warning = state.value?.fit?.warning
  // A point in water, and the wort is far from it.
  if (warning === 'one_point' && (state.value?.fit?.points[0]?.gravity_sg ?? 1.05) < 1.01)
    return tx('One point is only sure near {0}, and your wort is far from that. Add a second point in wort: its gravity before the yeast goes in, measured with a hydrometer.', [
      state.value?.fit?.points[0]?.gravity_sg.toFixed(3) ?? '',
    ])
  if (warning === 'one_point')
    return tx('One point is only sure near {0}. Further down the gravity is an estimate: before you bottle, measure with a hydrometer. Add a second point far from the first, best in plain water (1.000).', [
      state.value?.fit?.points[0]?.gravity_sg.toFixed(3) ?? '',
    ])
  if (warning === 'dips')
    return tx('This curve falls in between, so a fermenting beer can look finished. Add or remove a point to replace it.')
  if (warning === 'straight_line')
    return tx('A curve through these points would fall in between, so they get a straight line. Check the point that is off the most.')
  return ''
})

/** A newest reading outside the points: the fit only guesses there. */
const outside = computed(() => {
  const fit = state.value?.fit
  const tilt = fit?.latest_tilt
  if (!fit || tilt == null || fit.points.length < 2) return ''
  const tilts = fit.points.map((point) => point.angle)
  const [low, high] = [Math.min(...tilts), Math.max(...tilts)]
  // The sensor's own repeatability; the point of the reading itself is no news.
  if (tilt >= low - 1 && tilt <= high + 1) return ''
  return tx('The newest reading has a tilt of {0}°. Your points go from {1}° to {2}°, so its gravity is a guess.', [
    tilt.toFixed(1), low.toFixed(1), high.toFixed(1),
  ])
})

/** What an empty tilt box stands for: it may be from before the beer was measured. */
const latestTilt = computed(() => {
  const { latest_tilt: tilt, latest_tilt_at: at } = state.value ?? {}
  if (tilt == null || !at) return ''
  return tx('Without a tilt, the newest reading is used: {0}°, {1}.', [tilt.toFixed(1), formatDateTime(at)])
})

const summary = computed(() => {
  const fit = state.value?.fit
  if (!fit) return tx('Off: gravity is stored as the device sends it')
  const count = fit.points.length
  const how =
    fit.method === 'quadratic'
      ? tx('curve fitted to {0} points', [count])
      : fit.method === 'linear'
        ? tx('straight line through {0} points', [count])
      : METHOD_LABELS[fit.method] || fit.method
  return tx('On: {0}', [how])
})

const applyLabel = computed(() => {
  if (state.value?.fit) return props.batchId != null ? tx("Recalculate this batch's readings") : tx('Recalculate stored readings')
  return props.batchId != null ? tx("Restore this batch's readings as sent") : tx('Restore stored readings as sent')
})

/** "+0.0004" style, in SG points; blank when there is nothing to show. */
function residualLabel(value?: number | null) {
  if (value == null) return '–'
  const rounded = Math.abs(value) < 0.00005 ? 0 : value
  return `${rounded >= 0 ? '+' : ''}${rounded.toFixed(4)}`
}

/** A refused request: show the server's reason, carry on with `null`. */
const showRefusal = onRefused((refused): null => {
  error.value = refusalText(refused)
  return null
})

async function load() {
  loading.value = true
  try {
    const loaded = await getCalibration(props.deviceId).catch(showRefusal)
    if (loaded) state.value = loaded
  } catch {
    error.value = tx('Could not load the calibration.')
  } finally {
    loading.value = false
  }
}

/** The saved points as the PUT takes them back. */
const savedPoints = () =>
  (state.value?.fit?.points || []).map((p) => ({
    angle: p.angle,
    gravity_sg: p.gravity_sg,
    note: p.note ?? null,
    taken_at: p.taken_at ?? null,
    source: p.source === 'latest_reading' ? 'latest_reading' : 'manual',
    reading_id: p.reading_id ?? null,
  }))

async function save(points: unknown[], done: string) {
  busy.value = true
  message.value = ''
  error.value = ''
  try {
    const saved = await saveCalibration(props.deviceId, points).catch(showRefusal)
    if (!saved) return false
    state.value = saved
    message.value = done
    return true
  } catch {
    error.value = tx('Could not save the calibration.')
    return false
  } finally {
    busy.value = false
  }
}

async function addPoint() {
  const gravity = gravityOf(Number(newGravity.value.replace(',', '.')))
  if (!Number.isFinite(gravity)) {
    error.value = tx('Enter the known gravity as a number, e.g. 1.060.')
    return
  }
  const tiltText = newTilt.value.trim().replace(',', '.')
  const point: Record<string, unknown> = { gravity_sg: gravity }
  if (tiltText) {
    const tilt = Number(tiltText)
    if (!Number.isFinite(tilt)) {
      error.value = tx('Enter the tilt in degrees, or leave it empty to use the latest reading.')
      return
    }
    point.angle = tilt
  } else {
    point.from_latest_reading = true
  }
  const saved = await save(
    [...savedPoints(), point],
    tx('Saved. New readings use it; recalculate to update the stored ones.')
  )
  if (saved) {
    newGravity.value = ''
    newTilt.value = ''
  }
}

async function removePoint(index: number) {
  const points = savedPoints().filter((_, i) => i !== index)
  if (points.length === 0) return removeCalibration()
  const sure = await askFirst({
    title: tx('Remove the point at {0} SG?', [state.value?.fit?.points[index]?.gravity_sg.toFixed(3) ?? '']),
    description: tx('To have it back you must measure it again.'),
    confirmLabel: tx('Remove point'),
  })
  if (sure) await save(points, tx('Point removed.'))
}

async function removeCalibration() {
  const sure = await askFirst({
    title: tx('Remove the calibration?'),
    description: tx('The points you measured are deleted: {0}. To calibrate again you must measure them again.', [savedPoints().length]),
    confirmLabel: tx('Remove calibration'),
  })
  if (sure) await clearFit()
}

async function clearFit() {
  busy.value = true
  message.value = ''
  error.value = ''
  try {
    const cleared = await clearCalibration(props.deviceId).catch(showRefusal)
    if (!cleared) return
    state.value = cleared
    message.value =
      tx('Calibration removed. New readings are stored as sent; recalculate to restore the stored ones.')
  } catch {
    error.value = tx('Could not remove the calibration.')
  } finally {
    busy.value = false
  }
}

/** Without a batch it is every beer the device ever measured (#439). */
async function mayChangeAll() {
  const would = await applyCalibration(props.deviceId, { dry_run: true }).catch(showRefusal)
  if (!would) return false
  return !would.changed || askFirst({
    title: tx('Change the readings of all its batches?'),
    description: tx(
      'Readings that get another gravity: {0}. Batches they are in: {1}, finished beers too. The gravities they have now are not kept.',
      [would.changed, would.batches ?? '']
    ),
    confirmLabel: applyLabel.value,
    cancelLabel: tx('Leave them'),
  })
}

async function applyToReadings() {
  busy.value = true
  message.value = ''
  error.value = ''
  try {
    if (props.batchId == null && !(await mayChangeAll())) return
    const body = props.batchId != null ? { batch_id: props.batchId } : {}
    const result = await applyCalibration(props.deviceId, body).catch(showRefusal)
    if (!result) return
    message.value = tx('Recalculated {0}.', [plural(result.updated, 'reading')])
    if (result.kept) message.value += ' ' + tx('Corrected by hand, and left as they are: {0}.', [result.kept])
  } catch {
    error.value = tx('Could not recalculate the readings.')
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>
