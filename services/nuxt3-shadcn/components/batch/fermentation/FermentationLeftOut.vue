<script setup lang="ts">
/**
 * What the chart and the figures leave out, and why: a gravity or temperature
 * that cannot be right (#312), and a reading dated in the future (#313). The
 * server decides which (`modules/readings_that_count.py`); all of them stay
 * under All readings.
 */
import { computed } from 'vue'
import { plural } from '~/lib/plural'
import type { ChartData } from '@/composables/useFermentationSeries'

const props = defineProps<{
  data: ChartData | null
  /** Device id (as string) -> name. */
  deviceNames: Record<string, string>
}>()

const emit = defineEmits<{
  'open-readings': []
}>()

const gravity = computed(() => props.data?.impossible_gravity ?? [])
const temperature = computed(() => props.data?.impossible_temperature ?? [])
const future = computed(() => props.data?.future_reading_id?.length ?? 0)
const namesOf = (ids: number[] = []) => ids.map((id) => props.deviceNames[String(id)]).filter(Boolean).join(', ')
/** The devices that send what looks like Plato, but are set to SG. */
const plato = computed(() => namesOf(props.data?.plato_device_id))
/** The other way round: 1.050 °P reads like a finished beer (#335). */
const sg = computed(() => namesOf(props.data?.sg_device_id))
const otherUnit = computed(() => namesOf(props.data?.other_unit_device_id))
/** The newest one, as it came. */
const newest = (values: { value: number }[], digits: number) => values[values.length - 1]?.value.toFixed(digits)
</script>

<template>
  <div
    v-if="gravity.length || temperature.length || future || sg || otherUnit"
    class="mt-2 space-y-1 rounded-md border border-warn/40 bg-warn/10 p-3 text-sm text-foreground"
    data-testid="left-out-note"
  >
    <p v-if="gravity.length" data-testid="left-out-gravity">
      Gravity left out for {{ plural(gravity.length, 'reading') }}: a value like {{ newest(gravity, 3) }} cannot be right.
    </p>
    <p v-if="plato" data-testid="left-out-plato">
      {{ plato }}: this looks like degrees Plato. Compare the unit on the device with the one in
      <NuxtLink to="/settings#devices" class="font-medium underline">Settings &gt; External Devices</NuxtLink>.
    </p>
    <p v-if="sg" data-testid="left-out-sg">
      {{ sg }}: this looks like specific gravity, but is taken as degrees Plato, so the beer seems finished when it is not. Compare the unit on the device with the one in
      <NuxtLink to="/settings#devices" class="font-medium underline">Settings &gt; External Devices</NuxtLink>.
    </p>
    <p v-if="otherUnit" data-testid="left-out-other-unit">
      {{ otherUnit }}: some gravities were stored in the unit it was set to before, so they are wrong. Work them out again with the button under Calibration in
      <NuxtLink to="/settings#devices" class="font-medium underline">Settings &gt; External Devices</NuxtLink>.
    </p>
    <p v-if="temperature.length" data-testid="left-out-temperature">
      Temperature left out for {{ plural(temperature.length, 'reading') }}: a value like {{ newest(temperature, 1) }} °C cannot be right. If more follow, check the thermometer.
    </p>
    <p v-if="future" data-testid="left-out-future">
      Dated in the future, and not counted until then: {{ plural(future, 'reading') }}. Correct the date if it is wrong.
    </p>
    <button
      type="button"
      class="underline pointer-coarse:min-h-10"
      data-testid="left-out-open"
      @click="emit('open-readings')"
    >
      Show all readings
    </button>
  </div>
</template>
