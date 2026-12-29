<template>
  <Dialog v-model:open="isOpen">
    <DialogTrigger as-child>
      <slot>
        <Button variant="outline" size="sm" class="gap-1">
          <Icon name="lucide:calculator" class="h-4 w-4" />
          CALC
        </Button>
      </slot>
    </DialogTrigger>
    <DialogContent class="sm:max-w-[500px]" nothing-to-save>
      <DialogHeader>
        <DialogTitle>Yeast Pitch Rate Calculator</DialogTitle>
        <DialogDescription>
          Calculate the optimal yeast pitch rate for your batch
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 py-4">
        <!-- Input Parameters -->
        <div class="grid grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="batch-size">Batch Size (L)</Label>
            <Input
              id="batch-size"
              v-model.number="batchSize"
              type="number"
              step="0.1"
              min="1"
            />
          </div>
          <div class="space-y-2">
            <Label for="og">Original Gravity</Label>
            <Input
              id="og"
              v-model.number="og"
              type="number"
              gravity
              step="0.001"
              min="1.000"
              max="1.200"
            />
          </div>
        </div>

        <div class="space-y-2">
          <Label for="pitch-rate">Pitch Rate (million cells/mL/°P)</Label>
          <Select v-model="selectedPitchRate">
            <SelectTrigger id="pitch-rate">
              <SelectValue placeholder="Select pitch rate" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="choice in PITCH_RATE_CHOICES" :key="choice.value" :value="String(choice.value)">{{ choice.label }}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div class="space-y-2">
          <Label for="yeast-type">Yeast Type</Label>
          <Select v-model="yeastPack">
            <SelectTrigger id="yeast-type">
              <SelectValue placeholder="Select yeast type" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="choice in YEAST_PACK_CHOICES" :key="choice.value" :value="choice.value">{{ choice.label }}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <!-- Results -->
        <div class="mt-6 p-4 bg-muted rounded-lg space-y-3">
          <h4 class="font-semibold text-card-foreground">Calculated Results</h4>
          <YeastAmount name="pitch" :answer="answer" :dry="yeastPack === 'dry'" :loading="loading" plato />
          <CalculatorStatus name="pitch" :missing="missing" :error="error" :stale="!!answer" />
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="isOpen = false">Close</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
/**
 * How much yeast this recipe needs, worked out by the server (#261, #428). It
 * starts from the recipe's own yeast: a lager at the lager rate, dry yeast in
 * grams. Nothing is asked while the dialog is closed: it is on every recipe
 * page.
 */
import { ref, watch } from 'vue'
import CalculatorStatus from '@/components/tools/CalculatorStatus.vue'
import YeastAmount from '@/components/YeastAmount.vue'
import { useYeastPitch } from '@/composables/useYeastPitch'
import { tx } from '@/lib/translate'
import {
  PITCH_RATE_CHOICES, YEAST_PACKS, YEAST_PACK_CHOICES, isDryYeast, pitchRateOf,
  type PitchedYeast, type YeastPack,
} from '@/lib/yeastPitch'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

interface Props {
  /** None when the recipe has none, like the gravity. */
  initialBatchSize?: number | null
  /** None when the recipe has none: the box is empty then, and nothing is counted. */
  initialOG?: number | null
  /** The yeast that ferments the beer; none in a recipe without one. */
  yeast?: PitchedYeast | null
}

const props = withDefaults(defineProps<Props>(), {
  initialBatchSize: null,
  initialOG: null,
  yeast: null,
})

const isOpen = ref(false)
const batchSize = ref(props.initialBatchSize || null)
const og = ref(props.initialOG)
const selectedPitchRate = ref('')
const yeastPack = ref<YeastPack>('liquid')

// Watch for prop changes to update values
watch(() => props.initialBatchSize, (val) => {
  batchSize.value = val || null
})
watch(() => props.initialOG, (val) => {
  og.value = val
})
watch(
  [() => pitchRateOf(props.yeast), () => isDryYeast(props.yeast)] as const,
  ([rate, dry]) => {
    selectedPitchRate.value = String(rate)
    yeastPack.value = dry ? 'dry' : 'liquid'
  },
  { immediate: true }
)

const { missing, answer, loading, error } = useYeastPitch(
  '/api/calculators/yeast-starter',
  { og: tx('Original Gravity'), volume: tx('Batch Size') },
  () => ({
    og: og.value,
    volume: batchSize.value,
    rate: Number(selectedPitchRate.value),
    pack: YEAST_PACKS[yeastPack.value],
  }),
  () => isOpen.value
)
</script>
