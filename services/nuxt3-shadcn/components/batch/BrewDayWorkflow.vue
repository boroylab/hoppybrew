<script setup lang="ts">
/**
 * Guided Brew Day workflow (#brew-day).
 *
 * Brew day broken into independent, collapsible phase cards — Initialization,
 * Mashing, Boil, Chilling, Cleaning. No gating: it's a personal aid, so any
 * phase can be opened and worked in any order. State (checklist, timer, pH
 * readings, …) persists on the batch via `brew_day_state`.
 *
 * The four brew-day volumes (#457) are asked for on the card where each is
 * measured: water in on Mashing, pre-boil and post-boil on Boil, into the
 * fermenter on Chilling. They are batch columns, not part of
 * `brew_day_state`, because the batch page's "Where the wort went" card and
 * the equipment averages read them; each prompt saves its own column.
 *
 * Split into a card per phase and a composable per concern (#66). Every
 * piece of state -- the saved state and its save, the one-second clock, the
 * alarms, the half-typed number boxes -- is created here, in the workflow's
 * own setup: a phase card's contents are unmounted whenever it is collapsed,
 * so nothing that must outlive that may live in a card.
 */
import { computed, reactive, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import BrewDayBoilPhase from '@/components/batch/brewday/BrewDayBoilPhase.vue'
import BrewDayBrewTimer from '@/components/batch/brewday/BrewDayBrewTimer.vue'
import BrewDayChillPhase from '@/components/batch/brewday/BrewDayChillPhase.vue'
import BrewDayCleaningPhase from '@/components/batch/brewday/BrewDayCleaningPhase.vue'
import BrewDayInitPhase from '@/components/batch/brewday/BrewDayInitPhase.vue'
import BrewDayMashPhase from '@/components/batch/brewday/BrewDayMashPhase.vue'
import BrewDayStepCard from '@/components/batch/brewday/BrewDayStepCard.vue'
import BrewDayUnsaved from '@/components/batch/brewday/BrewDayUnsaved.vue'
import {
  ALARM_STALE_AFTER_MIN,
  BREW_DAY_INIT_TASKS,
  BREW_DAY_PHASES,
  brewDayCurrentPhase,
  parseBrewDayNumber,
  SPARGE_HEAT_OFF,
  type BrewDayFermentableLine,
  type BrewDayHopLine,
  type BrewDayMiscLine,
  type BrewDayWorkflowBatch,
  type BrewDayYeastLine,
} from '@/composables/brewDay'
import { brewDayWater } from '@/composables/brewDayWater'
import type { Batch } from '@/composables/useBatches'
import { useBrewDayAlarms } from '@/composables/useBrewDayAlarms'
import { useBrewDayBoil } from '@/composables/useBrewDayBoil'
import { useBrewDayClock } from '@/composables/useBrewDayClock'
import { useBrewDayMash } from '@/composables/useBrewDayMash'
import { useBrewDayMashPh } from '@/composables/useBrewDayMashPh'
import { useBrewDayNumberBox } from '@/composables/useBrewDayNumberBox'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useBrewDayState } from '@/composables/useBrewDayState'
import { useFermentationReadings } from '@/composables/useFermentationReadings'
import { pitchingRange } from '@/composables/brewDayPitching'
import type { FermentationPlan } from '@/composables/fermentationSeries/plan'
import { useScreenAwake } from '@/composables/useScreenAwake'
import { formatShortDateTime } from '@/lib/dates'
import { currentLanguage, tx } from '@/lib/translate'

const props = defineProps<{ batch: BrewDayWorkflowBatch }>()
// brew_day_state is persisted directly (see useBrewDayState); the legacy
// update-batch event is still declared so the parent's listener isn't flagged.
defineEmits<{ (e: 'update-batch', payload: Partial<Batch>): void }>()
const batch = () => props.batch

const { state } = useBrewDayState(batch)
const { readOnly } = useCurrentUser()

// Which phases are expanded — UI-only, NOT persisted (persisting it made every
// expand/collapse trigger a save + refetch, which looked like a page reload).
// It opens on the phase the brew is actually in.
const openPhases = ref<string[]>([brewDayCurrentPhase(state)])
// Independent open/close per phase (no gating, multiple can be open).
function isOpen(key: string) {
  return openPhases.value.includes(key)
}
function toggle(key: string) {
  openPhases.value = isOpen(key)
    ? openPhases.value.filter((k) => k !== key)
    : [...openPhases.value, key]
}

const initDoneCount = computed(
  () => BREW_DAY_INIT_TASKS.filter((t) => state.init[t.key]).length
)

// Brew bill for the Initialization phase — what to mill / lay out / build.
const fermentables = computed<BrewDayFermentableLine[]>(() => props.batch?.inventory_fermentables || [])
const hops = computed<BrewDayHopLine[]>(() => props.batch?.inventory_hops || [])
const miscs = computed<BrewDayMiscLine[]>(() => props.batch?.inventory_miscs || [])
const yeasts = computed<BrewDayYeastLine[]>(() => props.batch?.inventory_yeasts || [])

const clock = useBrewDayClock(state)
const mashData = useBrewDayMash(batch, state)
const water = computed(() => brewDayWater(props.batch, mashData.equipment.value))
const phData = useBrewDayMashPh(batch, state, fermentables, () => water.value.mashWater)
const boilData = useBrewDayBoil(batch, state, hops, miscs, clock, fermentables)
const { alarm, soundIsOff, rearmAlarms } = useBrewDayAlarms(batch, state, {
  now: clock.now,
  mashElapsedMin: clock.mashElapsedMin,
  plannedMashEndMin: mashData.plannedMashEndMin,
  spargeHeatAtMin: mashData.spargeHeatAtMin,
  boilElapsedSec: clock.boilElapsedSec,
  boilTime: boilData.boilTime,
  boilAdditions: boilData.boilAdditions,
  additionDue: boilData.additionDue,
})
// While something is still to come: not for a timer somebody forgot to stop.
const aTimerCounts = computed(() => {
  if (state.whirlpoolStartedAt) return !clock.whirlpoolDone.value
  if (state.boilStartedAt) return (clock.boilElapsedMin.value ?? 0) < boilData.boilTime.value
  return Boolean(state.mashStartedAt) && (clock.mashElapsedMin.value ?? 0) < ALARM_STALE_AFTER_MIN
})
useScreenAwake(aTimerCounts)
// Handed to the phase cards whole; `reactive` unwraps the refs for them.
const mash = reactive(mashData)
const ph = reactive(phData)
const boil = reactive(boilData)

// ── Timers ──────────────────────────────────────────────────────────────────
function startBrewDay() {
  state.brewStartedAt = new Date().toISOString()
}
// "reset" stands where the start button was, so a double tap with wet hands
// took the start time away again. It cannot be had back, so it asks.
const confirmDialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
async function mayReset(startedAt: string | null) {
  if (!startedAt) return false
  return (await confirmDialog.value?.ask({
    title: tx('Reset this timer?'),
    description: tx('It was started at {0}. That time is not kept.', [formatShortDateTime(startedAt)]),
    confirmLabel: tx('Reset timer'),
    cancelLabel: tx('Keep it running'),
  })) ?? false
}
async function resetBrewTimer() {
  if (!(await mayReset(state.brewStartedAt))) return
  state.brewStartedAt = null
}
function startMashing() {
  // From the click, not from onMounted: a browser only unlocks audio and only
  // grants a notification prompt during a user gesture (#324).
  alarm.arm()
  rearmAlarms('mash:')
  state.alarmLanguage = currentLanguage()
  state.mashStartedAt = new Date().toISOString()
}
async function resetMashTimer() {
  if (!(await mayReset(state.mashStartedAt))) return
  state.mashStartedAt = null
  rearmAlarms('mash:')
}
function startBoil() {
  alarm.arm()
  rearmAlarms('boil:')
  state.alarmLanguage = currentLanguage()
  state.boilStartedAt = new Date().toISOString()
}
async function resetBoilTimer() {
  if (!(await mayReset(state.boilStartedAt))) return
  state.boilStartedAt = null
  rearmAlarms('boil:')
}
function startWhirlpool() {
  state.whirlpoolStartedAt = new Date().toISOString()
}
async function resetWhirlpool() {
  if (!(await mayReset(state.whirlpoolStartedAt))) return
  state.whirlpoolStartedAt = null
}
function onSpargeHeatInput(v: string) {
  state.spargeHeatMinutes = parseBrewDayNumber(v) ?? SPARGE_HEAT_OFF
  rearmAlarms('mash:sparge-heat')
}

// ── Chilling ────────────────────────────────────────────────────────────────
const { text: chillTempInput, onInput: onChillTempInput } = useBrewDayNumberBox(
  () => state.chillTemp,
  (n) => (state.chillTemp = n)
)
// The first step of the fermentation plan, for a yeast that does not say what
// it works at. Without an answer the general figure stands.
const { getFermentationPlan } = useFermentationReadings()
const planStart = ref<number | null>(null)
async function loadPlanStart() {
  const { id, fermentation_profile_id: profile, fermentation_plan: kept } = props.batch ?? {}
  planStart.value = null
  if (!id || (!profile && !kept)) return
  try {
    const plan = await getFermentationPlan<Partial<FermentationPlan> | null>(id)
    planStart.value = plan?.steps?.[0]?.temperature_c ?? null
  } catch {
    // Said as a general figure on the card.
  }
}
const pitching = computed(() => pitchingRange(yeasts.value, planStart.value))
const yeastNames = computed(() =>
  yeasts.value.map((y) => y.name).filter(Boolean).join(', ')
)

onMounted(() => {
  clock.startTicking()
  mashData.loadMashSteps()
  phData.loadTargetWater()
  mashData.loadEquipment()
  loadPlanStart()
})
onBeforeUnmount(() => {
  clock.stopTicking()
  alarm.dispose()
})
// Reload when the selected profiles change.
watch(() => props.batch?.mash_profile_id, mashData.loadMashSteps)
watch(() => props.batch?.target_water_profile_id, phData.loadTargetWater)
watch(() => props.batch?.equipment_id, mashData.loadEquipment)
watch(() => props.batch?.fermentation_profile_id, loadPlanStart)
</script>

<template>
  <div class="space-y-3">
    <ConfirmDialog ref="confirmDialog" />
    <BrewDayUnsaved :batch-id="props.batch?.id" />
    <BrewDayBrewTimer v-if="clock.elapsed.value" :elapsed="clock.elapsed.value" :read-only="readOnly" @reset="resetBrewTimer" />

    <!-- Independent collapsible phase cards (brewday/BrewDayStepCard.vue) -->
    <BrewDayStepCard
      v-for="phase in BREW_DAY_PHASES"
      :key="phase.key"
      :icon="phase.icon"
      :label="phase.label"
      :open="isOpen(phase.key)"
      :read-only="readOnly"
      @toggle="toggle(phase.key)"
    >
      <template #badge>
        <span
          v-if="phase.key === 'init' && initDoneCount > 0"
          class="rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground"
        >
          {{ initDoneCount }}/{{ BREW_DAY_INIT_TASKS.length }}
        </span>
      </template>

        <BrewDayInitPhase
          v-if="phase.key === 'init'"
          :state="state"
          :fermentables="fermentables"
          :hops="hops"
          :miscs="miscs"
          :yeasts="yeasts"
          :water="water"
          @start="startBrewDay"
        />
        <BrewDayMashPhase
          v-else-if="phase.key === 'mashing'"
          :batch="props.batch"
          :state="state"
          :mash-elapsed="clock.mashElapsed.value"
          :mash-elapsed-min="clock.mashElapsedMin.value"
          :sound-is-off="soundIsOff"
          :mash="mash"
          :ph="ph"
          :additions="boil.mashAdditions"
          :water="water"
          @start="startMashing"
          @reset="resetMashTimer"
          @sparge-heat="onSpargeHeatInput"
        />
        <BrewDayBoilPhase
          v-else-if="phase.key === 'boil'"
          :batch="props.batch"
          :state="state"
          :boil-elapsed="clock.boilElapsed.value"
          :sound-is-off="soundIsOff"
          :whirlpool-elapsed="clock.whirlpoolElapsed.value"
          :whirlpool-done="clock.whirlpoolDone.value"
          :boil="boil"
          @start="startBoil"
          @reset="resetBoilTimer"
          @start-whirlpool="startWhirlpool"
          @reset-whirlpool="resetWhirlpool"
        />
        <BrewDayChillPhase
          v-else-if="phase.key === 'chilling'"
          :batch="props.batch"
          :state="state"
          :chill-temp-input="chillTempInput"
          :pitching="pitching"
          :yeast-names="yeastNames"
          @chill-temp="onChillTempInput"
        />
        <BrewDayCleaningPhase v-else-if="phase.key === 'cleaning'" :state="state" />
        <!-- Fallback (shouldn't hit) -->
        <p v-else class="text-sm text-muted-foreground">Coming soon.</p>
    </BrewDayStepCard>
  </div>
</template>
