<script setup lang="ts">
/**
 * The Water Profile card of the planning phase: source water, target brewing
 * profile, the target's ions and its radar star.
 *
 * Extracted from BatchPlanningPhase.vue (#66) together with everything only
 * this card used: the two profile lists, the selection (the batch's own, #352),
 * the #137 de-duplication and the description text. The card fetches in its own
 * `onMounted`; nothing else on the page reads this state. A choice is written
 * by emitting `update-batch`.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { Batch } from '@/composables/useBatches'
import { onRefused } from '@/composables/useApi'
import { useWaterProfiles } from '@/composables/useWaterProfiles'
import { waterProfileDescription } from '@/lib/waterCharacter'

const props = defineProps<{
  batch: Batch
  /** A viewer: the profiles are shown, not chosen (#628). */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  'update-batch': [data: Partial<Batch>]
}>()

const { listWaterProfiles } = useWaterProfiles()

// Water profile selection state (profiles live under /profiles/water)
interface WaterProfileSummary {
  id: number
  name: string
  profile_type: string
  calcium?: number
  magnesium?: number
  sodium?: number
  sulfate?: number
  chloride?: number
  bicarbonate?: number
  /** The API's own default source water (RO), picked when nothing is saved. */
  is_default?: boolean
}
const sourceWaterProfiles = ref<WaterProfileSummary[]>([])
const targetWaterProfiles = ref<WaterProfileSummary[]>([])
const loadingWaterProfiles = ref(false)
const selectedSourceWaterProfileId = ref<string | null>(null)
const selectedTargetWaterProfileId = ref<string | null>(null)

const selectedTargetWaterProfile = computed(() => {
  if (!selectedTargetWaterProfileId.value) return null
  return (
    targetWaterProfiles.value.find(
      (p) => String(p.id) === selectedTargetWaterProfileId.value
    ) || null
  )
})

/** If no explicit source selection is available, prefer the backend-marked default. */
function pickDefaultSource() {
  if (selectedSourceWaterProfileId.value) return
  const defaultSource =
    sourceWaterProfiles.value?.find?.((p) => p?.is_default) ||
    sourceWaterProfiles.value?.find?.((p) =>
      String(p?.name || '').toLowerCase().includes('reverse osmosis')
    ) ||
    sourceWaterProfiles.value?.find?.((p) =>
      String(p?.name || '').toLowerCase().includes('(ro)')
    )
  if (defaultSource?.id != null) {
    selectedSourceWaterProfileId.value = String(defaultSource.id)
  }
}

async function fetchWaterProfiles() {
  try {
    loadingWaterProfiles.value = true
    // Both lists in parallel; a refused one is shown as empty.
    const [sourceProfiles, targetProfiles] = await Promise.all([
      listWaterProfiles('source').catch(onRefused(() => [])),
      listWaterProfiles('target').catch(onRefused(() => [])),
    ])
    sourceWaterProfiles.value = sourceProfiles || []
    targetWaterProfiles.value = targetProfiles || []

    pickDefaultSource()
  } catch (error) {
    console.error('Failed to fetch water profiles:', error)
  } finally {
    loadingWaterProfiles.value = false
  }
}

function handleSourceWaterProfileSelection(profileId: string) {
  emit('update-batch', { source_water_profile_id: parseInt(profileId) })
}

function handleTargetWaterProfileSelection(profileId: string) {
  // Keep legacy water_profile_id in sync (treat it as the target profile).
  emit('update-batch', {
    target_water_profile_id: parseInt(profileId),
    water_profile_id: parseInt(profileId),
  })
}

async function refreshWaterProfiles() {
  await fetchWaterProfiles()
}

const asId = (id: string | number | null | undefined) => (id == null ? null : String(id))

// What the batch has. A choice that was refused goes back to it (#352).
watch(
  () => props.batch?.source_water_profile_id,
  (id) => {
    selectedSourceWaterProfileId.value = asId(id)
    pickDefaultSource()
  },
  { immediate: true }
)

watch(
  () => props.batch?.target_water_profile_id ?? props.batch?.water_profile_id,
  (id) => { selectedTargetWaterProfileId.value = asId(id) },
  { immediate: true }
)

onMounted(() => {
  fetchWaterProfiles()
})
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-start gap-3">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="mdi:water" class="h-5 w-5 text-water" />
          Water Profile
        </CardTitle>
        <Button variant="ghost" size="sm" class="h-7 px-2 text-xs" as-child>
          <NuxtLink to="/profiles/water" title="Manage water profiles">
            <Icon name="mdi:open-in-new" class="h-4 w-4 mr-1" />
            Profiles
          </NuxtLink>
        </Button>
      </div>
    </CardHeader>
    <CardContent>
      <div class="space-y-4">
        <div v-if="loadingWaterProfiles" class="text-sm text-muted-foreground">
          Loading water profiles…
        </div>

        <template v-else>
          <!-- Selectors sit to the LEFT of the radar star, ion details below them. -->
          <div class="grid grid-cols-1 md:grid-cols-2 gap-4 md:items-center">
            <!-- Left: source/target selectors + ion details -->
            <div class="space-y-4">
              <!-- Source Water -->
              <div class="space-y-2">
                <div class="flex items-center justify-between gap-2">
                  <Label class="text-xs text-muted-foreground">Source Water</Label>
                  <Button variant="ghost" size="sm" class="h-7 px-2 text-xs" @click="refreshWaterProfiles" title="Refresh water profiles">
                    <Icon name="mdi:refresh" class="h-4 w-4" />
                  </Button>
                </div>
                <div v-if="sourceWaterProfiles.length === 0" class="flex items-center justify-between gap-2">
                  <p class="text-sm text-muted-foreground">No source profiles yet.</p>
                  <Button variant="outline" size="sm" class="h-8" as-child>
                    <NuxtLink to="/profiles/water" title="Create a source water profile">
                      <Icon name="mdi:plus" class="h-4 w-4 mr-1" />
                      Create
                    </NuxtLink>
                  </Button>
                </div>
                <div v-else class="flex items-center gap-2">
                  <Select
                    v-model="selectedSourceWaterProfileId"
                    :disabled="readOnly"
                    @update:modelValue="handleSourceWaterProfileSelection"
                  >
                    <SelectTrigger class="h-8">
                      <SelectValue placeholder="Select source water" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem v-for="p in sourceWaterProfiles" :key="p.id" :value="String(p.id)">
                        {{ p.name }}
                      </SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <!-- Target Profile -->
              <div class="space-y-2">
                <Label class="text-xs text-muted-foreground">Target Brewing Profile</Label>
                <div v-if="targetWaterProfiles.length === 0" class="flex items-center justify-between gap-2">
                  <p class="text-sm text-muted-foreground">No target profiles yet.</p>
                  <Button variant="outline" size="sm" class="h-8" as-child>
                    <NuxtLink to="/profiles/water" title="Create a target water profile">
                      <Icon name="mdi:plus" class="h-4 w-4 mr-1" />
                      Create
                    </NuxtLink>
                  </Button>
                </div>
                <div v-else class="flex items-center gap-2">
                  <Select
                    v-model="selectedTargetWaterProfileId"
                    :disabled="readOnly"
                    @update:modelValue="handleTargetWaterProfileSelection"
                  >
                    <SelectTrigger class="h-8">
                      <SelectValue placeholder="Select target profile" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem v-for="p in targetWaterProfiles" :key="p.id" :value="String(p.id)">
                        {{ p.name }}
                      </SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <!-- Ion details + description (when a target is selected) -->
              <div v-if="selectedTargetWaterProfile" class="space-y-3">
                <div class="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                  <div class="flex justify-between">
                    <span class="text-muted-foreground">Ca</span>
                    <span class="font-medium">{{ selectedTargetWaterProfile.calcium ?? 0 }} ppm</span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-muted-foreground">Mg</span>
                    <span class="font-medium">{{ selectedTargetWaterProfile.magnesium ?? 0 }} ppm</span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-muted-foreground">Na</span>
                    <span class="font-medium">{{ selectedTargetWaterProfile.sodium ?? 0 }} ppm</span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-muted-foreground">SO₄</span>
                    <span class="font-medium">{{ selectedTargetWaterProfile.sulfate ?? 0 }} ppm</span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-muted-foreground">Cl</span>
                    <span class="font-medium">{{ selectedTargetWaterProfile.chloride ?? 0 }} ppm</span>
                  </div>
                  <div class="flex justify-between">
                    <span class="text-muted-foreground">HCO₃</span>
                    <span class="font-medium">{{ selectedTargetWaterProfile.bicarbonate ?? 0 }} ppm</span>
                  </div>
                </div>
                <p class="text-xs text-muted-foreground leading-relaxed">
                  {{ waterProfileDescription(selectedTargetWaterProfile) }}
                </p>
              </div>
              <p v-else class="text-xs text-muted-foreground">
                Select a target brewing profile (style water). Your source water (e.g., RO) is used to build up to the target.
              </p>
            </div>

            <!-- Right: radar star -->
            <div v-if="selectedTargetWaterProfile" class="flex justify-center">
              <WaterRadarChart :ions="selectedTargetWaterProfile" :size="300" />
            </div>
          </div>
        </template>
      </div>
    </CardContent>
  </Card>
</template>
