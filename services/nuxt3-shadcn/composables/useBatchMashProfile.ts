/**
 * The mash profile a batch is planned with, and its steps (#25).
 *
 * Extracted from `BatchPlanningPhase.vue` (#66) with no change in behaviour.
 * `BatchMashProfileCard` draws it; this owns the list, the selection and the
 * step maths. The parent still decides when to load: it calls
 * `fetchMashProfiles` and `restoreMashSelection` from its `onMounted`, in the
 * same order as before.
 */
import { computed, ref, watch, type Ref } from 'vue'
import { RAMP_TO_BOIL_TEMP } from '@/composables/brewDay'
import { mashStepUntimed, toMashChartSteps, type LearnedRamps } from '@/composables/brewDayMash'

// Mash profile selection state (profiles live under /profiles/mash)
export interface MashProfileSummary {
  id: string
  name: string
}
interface MashStepApi {
  id: number
  name: string | null
  step_time: number | null
  step_temp: number | null
  ramp_time: number | null
  end_temp: number | null
  description: string | null
}

type MashStepView = {
  name: string
  temperature: number | null
  /** Null while nobody said how long it takes. */
  time: number | null
  description?: string
  rampTime?: number
}

/** The field of the batch this reads (#239); the card passes the whole batch. */
export interface MashProfileBatch {
  mash_profile_id?: number | string | null
}

export function useBatchMashProfile(
  batch: Ref<MashProfileBatch | null | undefined>,
  onSave: (payload: { mash_profile_id: number }) => void,
  buildUrl: (path: string) => string,
  /** The ramps the batch's equipment learned, as the brew day counts them (#333). */
  learnedRamps: () => LearnedRamps = () => ({})
) {
  const mashProfiles = ref<MashProfileSummary[]>([])
  const loadingMashProfiles = ref(false)
  const selectedMashProfileId = ref<string | null>(null)
  const mashProfileSteps = ref<MashStepApi[]>([])

  async function fetchMashProfiles() {
    try {
      loadingMashProfiles.value = true
      const response = await fetch(buildUrl('/mash'))
      if (response.ok) {
        const profiles: { id: number | string; name?: string | null }[] | null =
          await response.json()
        mashProfiles.value = (profiles || []).map((p) => ({
          id: String(p.id),
          name: String(p.name || 'Unnamed mash profile'),
        }))
      }
    } catch (error) {
      console.error('Failed to fetch mash profiles:', error)
    } finally {
      loadingMashProfiles.value = false
    }
  }

  async function fetchMashSteps(profileId: string) {
    try {
      const response = await fetch(buildUrl(`/mash/${profileId}/steps`))
      const steps = response.ok ? await response.json() : []
      // Another one was chosen, or this one went back, while it was read.
      if (selectedMashProfileId.value === profileId) mashProfileSteps.value = steps
    } catch (error) {
      console.error('Failed to fetch mash steps:', error)
      mashProfileSteps.value = []
    }
  }

  function handleMashProfileSelection(profileId: string) {
    selectedMashProfileId.value = profileId
    onSave({ mash_profile_id: parseInt(profileId) })
    fetchMashSteps(profileId)
  }

  async function refreshMashProfiles() {
    await fetchMashProfiles()
    if (selectedMashProfileId.value) {
      await fetchMashSteps(selectedMashProfileId.value)
    }
  }

  watch(
    () => batch.value?.mash_profile_id,
    (id) => {
      if (selectedMashProfileId.value !== (id == null ? null : String(id))) restoreMashSelection()
    }
  )

  /** Show the batch's own selection. */
  function restoreMashSelection() {
    const id = batch.value?.mash_profile_id
    selectedMashProfileId.value = id == null ? null : String(id)
    if (id != null) fetchMashSteps(String(id))
    else mashProfileSteps.value = []
  }

  const mashSteps = computed<MashStepView[]>(() => {
    const fromProfile = mashProfileSteps.value
      .map((s) => ({
        name: s.name || 'Mash Step',
        temperature: s.step_temp == null ? null : Number(s.step_temp),
        time: s.step_time == null ? null : Number(s.step_time),
        description: s.description || undefined,
        rampTime: s.ramp_time != null ? Number(s.ramp_time) : undefined,
      }))

    return fromProfile
  })

  // Normalized steps for the shared ProfileTemperatureChart (#99), with the
  // ramps of the brew day. A step without a temperature has no place on it, one
  // without a time no length.
  const mashChartSteps = computed(() => {
    const drawn = mashProfileSteps.value.filter((s) => s.step_temp != null)
    return toMashChartSteps(drawn.map((s) => ({ ...s, name: s.name || 'Mash Step' })), learnedRamps())
  })

  // Rests and ramps up to the end of the mash, as the brew day counts them: the
  // ramp to the boil is no mash. Not known while a step has no time.
  const totalMashTime = computed(() => {
    if (mashProfileSteps.value.some(mashStepUntimed)) return null
    return Math.round(
      mashChartSteps.value
        .filter((s) => s.temperature < RAMP_TO_BOIL_TEMP)
        .reduce((total, s) => total + s.hold + s.ramp, 0)
    )
  })

  return {
    mashProfiles,
    loadingMashProfiles,
    selectedMashProfileId,
    mashSteps,
    mashChartSteps,
    totalMashTime,
    fetchMashProfiles,
    handleMashProfileSelection,
    refreshMashProfiles,
    restoreMashSelection,
  }
}
