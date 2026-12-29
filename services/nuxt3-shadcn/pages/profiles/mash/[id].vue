<script setup lang="ts">
import { plural } from '~/lib/plural'
import { nextTick, ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ProfileTemperatureChart from '~/components/batch/ProfileTemperatureChart.vue'
import { refusedAs, saveRefusedAs } from '~/composables/useApi'
import { useCurrentUser } from '~/composables/useCurrentUser'
import { useMashProfiles } from '~/composables/useMashProfiles'
import { useOneAtATime } from '~/composables/useOneAtATime'
import { useToast } from '~/composables/useToast'
import { errorMessage } from '~/lib/errors'
import { isOldHochkurz } from '~/lib/mashTemplates'
import { isFilled } from '~/lib/numberBox'
import { tx } from '@/lib/translate'
import { useUnsavedForm } from '@/lib/unsavedForms'

definePageMeta({ layout: 'default' })

const route = useRoute()
const profileId = String(route.params.id || '')
const { getMashProfile, getMashSteps, addMashStep, updateMashStep, deleteMashStep, orderMashSteps } = useMashProfiles()
const { readOnly, load: loadUser } = useCurrentUser()
const router = useRouter()
const toast = useToast()
const { busy: saving, once } = useOneAtATime()

const loading = ref(false)
const error = ref<string | null>(null)

type MashProfile = { id: string; name?: string; notes?: string }

const profile = ref<MashProfile | null>(null)

type MashStep = {
  id: number
  name?: string | null
  type?: string | null
  step_temp?: number | null
  step_time?: number | null
  description?: string | null
}

const steps = ref<MashStep[]>([])

// Steps mapped for the shared temperature-vs-time chart (time in minutes). A
// step without a temperature isn't drawn: it would be a mash at 0 °C (#283).
const chartSteps = computed(() =>
  steps.value.filter((s) => s.step_temp != null).map((s) => ({
    name: s.name || s.type || 'Step',
    temperature: Number(s.step_temp),
    hold: Number(s.step_time) || 0,
    ramp: 0,
  }))
)

const stepFormOpen = ref(false)
const stepName = ref('')
const stepType = ref('')
const stepTemperature = ref<string | number>('')
const stepTime = ref<string | number>('')
const stepDescription = ref('')
/** The step being changed; null while one is added. */
const editedStep = ref<number | null>(null)
const stepError = ref('')
const confirmDialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
// Leaving with a half-written step asks first (#253).
const stepFilledIn = useUnsavedForm(
  () => [stepName.value, stepType.value, stepTemperature.value, stepTime.value, stepDescription.value],
  () => stepFormOpen.value
)

async function fetchProfile() {
  loading.value = true
  error.value = null
  try {
    profile.value = await getMashProfile<MashProfile>(profileId).catch(
      refusedAs(tx('Failed to load mash profile'))
    )

    const stepsData = await getMashSteps(profileId).catch(
      refusedAs(tx('Failed to load mash steps'))
    )
    steps.value = Array.isArray(stepsData) ? stepsData : []
  } catch (e: any) {
    error.value = e?.message || tx('Failed to load mash profile')
    profile.value = null
    steps.value = []
  } finally {
    loading.value = false
  }
}

function resetStepForm() {
  stepName.value = ''
  stepType.value = ''
  stepTemperature.value = ''
  stepTime.value = ''
  stepDescription.value = ''
  stepError.value = ''
  editedStep.value = null
}

function openStepForm(step?: MashStep) {
  resetStepForm()
  if (step) {
    editedStep.value = step.id
    stepName.value = step.name ?? ''
    stepType.value = step.type ?? ''
    stepTemperature.value = step.step_temp ?? ''
    stepTime.value = step.step_time ?? ''
    stepDescription.value = step.description ?? ''
  }
  stepFilledIn()
  stepFormOpen.value = true
  // The form is under the list, off the screen on a phone.
  nextTick(() => document.getElementById('step-name')?.focus())
}

/** Why the step can't be saved; '' when it can. */
function stepProblem(): string {
  if (!stepName.value.trim()) return tx('Give the step a name.')
  if (!isFilled(stepTemperature.value)) return tx('Enter the temperature of the step.')
  if (!isFilled(stepTime.value)) return tx('Enter how many minutes the step takes.')
  if (!Number.isInteger(Number(stepTime.value))) return tx('Enter the time in whole minutes.')
  return ''
}

const saveStep = once(async () => {
  stepError.value = stepProblem()
  if (stepError.value) return

  try {
    const figures = {
      name: stepName.value.trim(),
      step_temp: Number(stepTemperature.value),
      step_time: Number(stepTime.value),
    }
    const saved = editedStep.value === null
      ? addMashStep(profileId, {
          ...figures,
          type: stepType.value || undefined,
          description: stepDescription.value || undefined,
        })
      // An emptied box empties the figure: only what is sent is changed.
      : updateMashStep(editedStep.value, {
          ...figures,
          type: stepType.value || null,
          description: stepDescription.value || null,
        })
    await saved.catch(saveRefusedAs(tx('Failed to save mash step')))

    stepFormOpen.value = false
    resetStepForm()
    await fetchProfile()
  } catch (e: any) {
    // Beside the form: the steps are still there.
    stepError.value = e?.message || tx('Failed to save mash step')
  }
})

/** One place up (-1) or down (1): the curve and the length of the mash follow the order. */
const moveStep = once(async (index: number, by: -1 | 1) => {
  const ids = steps.value.map((step) => step.id)
  ids.splice(index + by, 0, ...ids.splice(index, 1))
  try {
    await orderMashSteps(profileId, ids).catch(saveRefusedAs(tx('The step was not moved')))
  } catch (e) {
    toast.error(errorMessage(e, tx('The step was not moved')))
  }
  await fetchProfile()
})

async function removeStep(step: MashStep) {
  const ok = await confirmDialog.value?.ask({
    title: tx('Delete this step?'),
    description: tx('"{0}" is taken out of this mash profile. This cannot be undone.', [step.name || tx('Step')]),
  })
  if (!ok) return
  try {
    await deleteMashStep(step.id).catch(saveRefusedAs(tx('Failed to delete the step')))
    if (editedStep.value === step.id) stepFormOpen.value = false
    await fetchProfile()
  } catch (e: any) {
    error.value = e?.message || tx('Failed to delete the step')
  }
}

onMounted(() => {
  loadUser()
  return fetchProfile()
})
</script>

<template>
  <div class="w-full py-6 space-y-6">
    <!-- A long name goes above the buttons, not in place of them (#468). -->
    <div class="flex flex-wrap items-start justify-between gap-4">
      <div class="min-w-0">
        <p class="text-sm text-muted-foreground">Mash Profile</p>
        <h1 class="text-3xl font-bold">{{ profile?.name || 'Mash Profile' }}</h1>
      </div>
      <div class="flex gap-2">
        <Button variant="outline" type="button" @click="router.push('/profiles/mash')">
          Back
        </Button>
        <Button v-if="!readOnly" type="button" @click="openStepForm()">Add Step</Button>
      </div>
    </div>

    <Card v-if="!loading && !error && chartSteps.length" class="mb-4">
      <CardHeader>
        <CardTitle>Temperature Schedule</CardTitle>
        <CardDescription>
          Mash temperature vs. time across {{ plural(chartSteps.length, 'step') }}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ProfileTemperatureChart
          :steps="chartSteps"
          time-unit="min"
          :height="220"
        />
      </CardContent>
    </Card>

    <Card>
      <CardHeader>
        <CardTitle>Profile Details</CardTitle>
        <CardDescription>{{ profile?.notes || 'Temperature steps and rests' }}</CardDescription>
      </CardHeader>
      <CardContent>
        <div v-if="loading" class="text-muted-foreground">Loading profile…</div>
        <div v-else-if="error" class="text-destructive">{{ error }}</div>
        <div v-else class="space-y-3">
          <div v-if="steps.length === 0" class="text-muted-foreground">
            No steps yet. Use Add Step to define the mash schedule.
          </div>
          <div v-else class="space-y-2">
            <p v-if="isOldHochkurz(steps)" class="text-sm text-warn" data-testid="old-hochkurz">
              This profile has no rest at about 63 °C, where most of the fermentable sugar is made: the beer comes out
              sweeter and fuller than a Hochkurz should. The usual rests are 63 °C for 40 min, 71 °C for 35 min and
              76 °C for 10 min.
            </p>
            <div
              v-for="(step, index) in steps"
              :key="step.id"
              class="flex items-center gap-3 rounded border border-border p-3"
              data-testid="mash-step"
            >
              <div class="min-w-0 flex-1">
                <div class="font-medium">{{ step.name || 'Step' }}</div>
                <div class="text-sm text-muted-foreground">
                  {{ tx(step.type || '—') }}
                  <span v-if="step.step_temp != null"> • {{ step.step_temp }}°C</span>
                  <span v-if="step.step_time != null"> • {{ step.step_time }} min</span>
                </div>
                <div v-if="step.description" class="text-sm text-muted-foreground">{{ step.description }}</div>
              </div>
              <DropdownMenu v-if="!readOnly">
                <DropdownMenuTrigger as-child>
                  <Button
                    variant="ghost" size="icon" class="shrink-0" :aria-label="`Actions: ${step.name || 'Step'}`"
                    data-testid="mash-step-menu">
                    <Icon name="mdi:dots-vertical" class="h-5 w-5" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem data-testid="mash-step-edit" @click="openStepForm(step)">
                    <Icon name="lucide:pencil" class="mr-2 h-4 w-4" />
                    Edit
                  </DropdownMenuItem>
                  <DropdownMenuItem v-if="index > 0" data-testid="mash-step-up" @click="moveStep(index, -1)">
                    <Icon name="lucide:arrow-up" class="mr-2 h-4 w-4" />
                    Move up
                  </DropdownMenuItem>
                  <DropdownMenuItem v-if="index < steps.length - 1" data-testid="mash-step-down" @click="moveStep(index, 1)">
                    <Icon name="lucide:arrow-down" class="mr-2 h-4 w-4" />
                    Move down
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    class="text-destructive focus:text-destructive" data-testid="mash-step-delete" @click="removeStep(step)">
                    <Icon name="lucide:trash-2" class="mr-2 h-4 w-4" />
                    Delete
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>

    <Card v-if="stepFormOpen">
      <CardHeader>
        <CardTitle>{{ editedStep === null ? 'Add Mash Step' : 'Change Mash Step' }}</CardTitle>
        <CardDescription>Define a rest step</CardDescription>
      </CardHeader>
      <CardContent class="space-y-4">
        <div class="space-y-2">
          <Label for="step-name">Step Name</Label>
          <Input id="step-name" v-model="stepName" placeholder="Beta rest" />
        </div>
        <div class="space-y-2">
          <Label for="step-type">Type</Label>
          <Input id="step-type" v-model="stepType" placeholder="Infusion" />
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="step-temperature">Temperature (°C)</Label>
            <Input id="step-temperature" v-model="stepTemperature" type="number" step="0.5" min="0" max="100" placeholder="65" />
          </div>
          <div class="space-y-2">
            <Label for="step-time">Time (min)</Label>
            <Input id="step-time" v-model="stepTime" type="number" inputmode="numeric" min="0" placeholder="60" />
          </div>
        </div>
        <div class="space-y-2">
          <Label for="step-description">Description</Label>
          <Input
            id="step-description"
            v-model="stepDescription"
            placeholder="Main conversion step"
          />
        </div>
        <p v-if="stepError" role="alert" class="text-sm text-destructive" data-testid="step-error">{{ stepError }}</p>
        <div class="flex items-center justify-end gap-2">
          <Button type="button" variant="outline" @click="stepFormOpen = false">Cancel</Button>
          <Button type="button" :disabled="saving" @click="saveStep">Save</Button>
        </div>
      </CardContent>
    </Card>
    <ConfirmDialog ref="confirmDialog" />
  </div>
</template>
