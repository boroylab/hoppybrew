<script setup lang="ts">
/**
 * The Yeast card of the planning phase (#26, #27) and its calculator dialog.
 *
 * Extracted from BatchPlanningPhase.vue (#66) together with everything only
 * this card used: the yeast rows, the pitch calculator, its defaults, and its
 * restore from the batch's `yeast_calc_settings`. Nothing else on the page
 * reads the calculator. Saving emits `update-batch`. How much yeast is needed is
 * the server's answer, the same as in the recipe's dialog and on the Tools page
 * (#261).
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { formatResult } from '@/composables/useCalculators'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import type { Batch } from '@/composables/useBatches'
import type { InventoryYeast } from '~/types/inventory'
import { tx } from '@/lib/translate'
import CalculatorStatus from '@/components/tools/CalculatorStatus.vue'
import YeastAmount from '@/components/YeastAmount.vue'
import { useYeastPitch } from '@/composables/useYeastPitch'
import { decimalMark } from '@/lib/numbers'
import { YEAST_PACKS, isDryYeast, mainYeast, pitchRateOf } from '@/lib/yeastPitch'

/**
 * A batch yeast as this card reads it. `amount_is_weight` is on the API's
 * yeast; the other keys are older spellings the card still falls back to.
 */
type YeastSource = InventoryYeast & {
  amount_is_weight?: boolean | null
  lab?: string
  tempMin?: number
  tempMax?: number
  target_temperature?: number
  targetTemp?: number
}

/** The calculator's inputs, as saved in `yeast_calc_settings`. */
type YeastCalcSettings = {
  /** Null when the batch has no size and none was typed. */
  volumeL: number | null
  /** Null when the recipe has none and none was typed. */
  og: number | null
  pitchRate: number
  viabilityPct: number
  /** Of a liquid yeast only. Until #261 a dry one saved a guess here: it is not read. */
  cellsPerPackB: number
}
type SavedYeastCalc = Partial<YeastCalcSettings> & { useBatchValues?: unknown }

const props = defineProps<{
  batch: Batch
  /** The target batch size in litres (the calculator's "batch value"). */
  batchSize: number
  /** The recipe's OG (the calculator's other "batch value"), or null when it has none. */
  og: number | null
  /** A viewer: the calculator works, its settings are not saved (#628). */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  'update-batch': [data: Partial<Batch>]
}>()

// Whether this drink's yeast is pitched by the calculator's rates at all, and
// what the card says when it is not (`pitching` in lib/beverageTypes.ts). A
// cider's is not: the card shows the note in the calculator's place.
const pitching = computed(() => beverageTypeDefinition(props.batch?.beverage_type).pitching)

// Yeast calculator (per batch)
const yeastCalcOpen = ref(false)
const yeastCalcUseBatchValues = ref(true)

const primaryInventoryYeast = computed(() => mainYeast<YeastSource>(props.batch?.inventory_yeasts))
const dry = computed(() => isDryYeast(primaryInventoryYeast.value))

const yeastCalc = ref<YeastCalcSettings>({
  volumeL: props.batchSize || null,
  og: props.og,
  pitchRate: pitchRateOf(primaryInventoryYeast.value), // M cells / mL / °P
  viabilityPct: 100,
  cellsPerPackB: YEAST_PACKS.liquid.cells_per_package_billions,
})

const { missing, answer, loading, error } = useYeastPitch(
  '/api/calculators/yeast-starter',
  {
    og: tx('Original Gravity'),
    volume: tx('Batch Volume'),
    rate: tx('Pitch Rate'),
    cells: tx('Cells per Pack'),
    viability: tx('Viability'),
  },
  () => ({
    og: yeastCalc.value.og,
    volume: yeastCalc.value.volumeL,
    rate: yeastCalc.value.pitchRate,
    viability: yeastCalc.value.viabilityPct,
    pack: dry.value ? YEAST_PACKS.dry : { yeast_form: 'liquid' as const, cells_per_package_billions: yeastCalc.value.cellsPerPackB },
  }),
  () => pitching.value.calculator
)

// The batch's own size and OG, unless the brewer typed others.
function applyBatchValues() {
  if (!yeastCalcUseBatchValues.value) return
  if (Number.isFinite(props.batchSize) && props.batchSize > 0) {
    yeastCalc.value.volumeL = props.batchSize
  }
  yeastCalc.value.og = props.og
}
watch([() => props.batchSize, () => props.og], applyBatchValues, { immediate: true })

/** What the count rests on besides the batch: figures typed for another size or an older pack (#332). */
const typedNotes = computed(() => {
  const { volumeL, og, viabilityPct } = yeastCalc.value
  const notes: string[] = []
  if (volumeL && props.batchSize > 0 && Number(volumeL) !== Number(props.batchSize)) {
    notes.push(tx('Counted for {0} L, typed in the calculator. This batch is {1} L.', [decimalMark(volumeL), decimalMark(props.batchSize)]))
  }
  if (og && props.og && Math.abs(Number(og) - props.og) >= 0.0005) {
    notes.push(tx('Counted for an OG of {0}, typed in the calculator. This batch has {1}.', [decimalMark(Number(og).toFixed(3)), decimalMark(props.og.toFixed(3))]))
  }
  if (viabilityPct && viabilityPct !== 100) {
    notes.push(tx('Counted with {0} % viability, typed in the calculator.', [decimalMark(viabilityPct)]))
  }
  return notes
})

function resetYeastCalcToDefaults() {
  yeastCalcUseBatchValues.value = true
  yeastCalc.value = {
    volumeL: props.batchSize || null,
    og: props.og,
    pitchRate: pitchRateOf(primaryInventoryYeast.value),
    viabilityPct: 100,
    cellsPerPackB: YEAST_PACKS.liquid.cells_per_package_billions,
  }
}

function saveYeastCalc() {
  emit('update-batch', {
    yeast_calc_settings: {
      ...yeastCalc.value,
      useBatchValues: yeastCalcUseBatchValues.value,
    },
  })
  yeastCalcOpen.value = false
}

/** The settings the batch has, or the usual ones: also after a save that was refused (#352). */
function restoreYeastCalc() {
  resetYeastCalcToDefaults()
  const saved = props.batch?.yeast_calc_settings as SavedYeastCalc | null | undefined
  if (saved && typeof saved === 'object') {
    yeastCalc.value = { ...yeastCalc.value, ...saved }
    if (saved.useBatchValues != null) yeastCalcUseBatchValues.value = Boolean(saved.useBatchValues)
  }
  // Saved settings hold the size and OG of that day; an OG made up for a
  // recipe without one was saved with them (#229).
  applyBatchValues()
}
watch(() => JSON.stringify(props.batch?.yeast_calc_settings ?? null), restoreYeastCalc)
onMounted(restoreYeastCalc)

const yeasts = computed(() => {
  const batchYeasts: YeastSource[] = Array.isArray(props.batch?.inventory_yeasts)
    ? props.batch.inventory_yeasts
    : []

  return batchYeasts.map((yeast) => ({
    name: String(yeast.name || ''),
    lab: String(yeast.laboratory || yeast.lab || ''),
    type: String(yeast.type || ''),
    form: String(yeast.form || ''),
    attenuation: yeast.attenuation ?? null,
    flocculation: yeast.flocculation ?? null,
    tempMin: yeast.min_temperature ?? yeast.tempMin ?? null,
    tempMax: yeast.max_temperature ?? yeast.tempMax ?? null,
    targetTemp: yeast.target_temperature ?? yeast.targetTemp ?? null,
  }))
})
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="mdi:bacteria" class="h-5 w-5 text-yeast" />
          Yeast
        </CardTitle>
        <div v-if="pitching.calculator" class="flex items-center gap-1">
          <DropdownMenu>
            <DropdownMenuTrigger as-child>
              <Button variant="ghost" size="icon" class="h-7 w-7" title="Yeast help">
                <Icon name="mdi:help-circle-outline" class="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" class="w-80">
              <DropdownMenuLabel>Yeast Pitching Help</DropdownMenuLabel>
              <DropdownMenuSeparator />
              <div class="px-3 py-2 text-sm space-y-2">
                <p class="text-muted-foreground">
                  The calculator shows a recommended total pitch for the full batch volume.
                </p>
                <ul class="list-disc pl-5 space-y-1 text-muted-foreground">
                  <li>
                    Dry yeast is counted at about 17 billion cells per gram, and needs no starter.
                  </li>
                  <li>
                    If you split 50L into 2×25L fermenters and pitch 1 sachet each, that’s 2 packs total.
                  </li>
                  <li>
                    Recommended packs may be higher at higher OG; underpitching often “works” but can stress yeast.
                  </li>
                </ul>
                <p class="text-muted-foreground">
                  Use the calculator to adjust pitch rate/viability or confirm your process.
                </p>
              </div>
            </DropdownMenuContent>
          </DropdownMenu>

          <Button
            variant="ghost"
            size="sm"
            class="h-7 px-2 text-xs"
            @click="yeastCalcOpen = true"
            title="Open yeast calculator"
          >
            <Icon name="mdi:calculator" class="h-4 w-4 mr-1" />
            Calculator
          </Button>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <p
        v-if="!pitching.calculator && pitching.note"
        class="mb-4 rounded-lg bg-yeast/10 p-3 text-sm text-muted-foreground"
        data-testid="yeast-pitching-note"
      >
        {{ pitching.note }}
      </p>
      <div v-if="pitching.calculator" class="p-3 bg-yeast/10 rounded-lg space-y-2 mb-4" data-testid="yeast-pitch-summary">
        <div class="flex justify-between text-sm">
          <span class="text-muted-foreground">Pitch Rate</span>
          <span class="font-medium">{{ formatResult(yeastCalc.pitchRate, 2) }} M cells/mL/°P</span>
        </div>
        <YeastAmount name="batch-yeast" :answer="answer" :dry="dry" :loading="loading" />
        <CalculatorStatus name="batch-yeast" :error="error" :stale="!!answer" />
        <p v-for="note in typedNotes" :key="note" class="text-sm text-warn" data-testid="yeast-typed-note">{{ note }}</p>
      </div>
      <div v-if="yeasts.length === 0" class="text-sm text-muted-foreground">
        No yeasts in this batch yet.
      </div>
      <div
        v-for="(yeast, idx) in yeasts"
        :key="idx"
        class="space-y-3"
      >
        <div class="flex items-start justify-between">
          <div>
            <p class="font-medium">{{ yeast.name }}</p>
            <p class="text-xs text-muted-foreground">{{ yeast.lab }} • {{ tx(yeast.type || '') }}</p>
          </div>
          <Badge variant="outline" class="text-xs">{{ tx(yeast.form || '') }}</Badge>
        </div>

        <div class="grid grid-cols-2 gap-2 text-sm">
          <div class="flex justify-between">
            <span class="text-muted-foreground">Attenuation</span>
            <span class="font-medium">{{ decimalMark(yeast.attenuation ?? '—') }}<span v-if="yeast.attenuation != null">%</span></span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted-foreground">Flocculation</span>
            <span class="font-medium">{{ yeast.flocculation ?? '—' }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted-foreground">Temp Range</span>
            <span class="font-medium">
              <template v-if="yeast.tempMin != null && yeast.tempMax != null">
                {{ decimalMark(yeast.tempMin) }}-{{ decimalMark(yeast.tempMax) }}°C
              </template>
              <template v-else-if="yeast.tempMin != null">Min {{ decimalMark(yeast.tempMin) }}°C</template>
              <template v-else-if="yeast.tempMax != null">Max {{ decimalMark(yeast.tempMax) }}°C</template>
              <template v-else>—</template>
            </span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted-foreground">Target</span>
            <span class="font-medium">
              <template v-if="yeast.targetTemp != null">{{ decimalMark(yeast.targetTemp) }}°C</template>
              <template v-else>—</template>
            </span>
          </div>
        </div>
      </div>
    </CardContent>
  </Card>

  <!-- Yeast Calculator Dialog -->
  <Dialog v-model:open="yeastCalcOpen">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>Yeast Calculator</DialogTitle>
        <DialogDescription>
          Adjust pitching parameters. The summary on the batch page updates automatically.
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 py-2">
        <div class="grid grid-cols-2 gap-3">
          <div class="space-y-1">
            <Label for="yc-volume">Batch Volume</Label>
            <div class="flex items-center gap-2">
              <Input
                id="yc-volume"
                v-model.number="yeastCalc.volumeL"
                type="number"
                min="1"
                step="0.5"
                @input="yeastCalcUseBatchValues = false"
              />
              <span class="text-sm text-muted-foreground">L</span>
            </div>
          </div>
          <div class="space-y-1">
            <Label for="yc-og">Original Gravity</Label>
            <Input
              id="yc-og"
              v-model.number="yeastCalc.og"
              type="number"
              gravity
              min="1.000"
              step="0.001"
              @input="yeastCalcUseBatchValues = false"
            />
          </div>
          <div class="space-y-1">
            <Label for="yc-pitch">Pitch Rate</Label>
            <div class="flex items-center gap-2">
              <Input id="yc-pitch" v-model.number="yeastCalc.pitchRate" type="number" min="0.1" step="0.05" />
              <span class="text-sm text-muted-foreground">M/mL/°P</span>
            </div>
          </div>
          <div class="space-y-1">
            <Label for="yc-viability">Viability</Label>
            <div class="flex items-center gap-2">
              <Input id="yc-viability" v-model.number="yeastCalc.viabilityPct" type="number" min="1" max="100" step="1" />
              <span class="text-sm text-muted-foreground">%</span>
            </div>
          </div>
          <div v-if="!dry" class="space-y-1 col-span-2">
            <Label for="yc-pack">Cells per Pack</Label>
            <div class="flex items-center gap-2">
              <Input id="yc-pack" v-model.number="yeastCalc.cellsPerPackB" type="number" min="10" step="10" />
              <span class="text-sm text-muted-foreground">B cells</span>
            </div>
          </div>
        </div>

        <div class="p-3 bg-muted/50 rounded-lg space-y-2">
          <YeastAmount name="calc-yeast" :answer="answer" :dry="dry" :loading="loading" plato />
          <CalculatorStatus name="calc-yeast" :missing="missing" :error="error" :stale="!!answer" />
        </div>
      </div>

      <DialogFooter>
        <Button
          variant="outline"
          @click="yeastCalcUseBatchValues = true; applyBatchValues()"
          title="Use the batch's size and OG for the calculator"
        >
          Use Batch Values
        </Button>
        <Button variant="outline" @click="resetYeastCalcToDefaults">Reset</Button>
        <Button variant="outline" @click="yeastCalcOpen = false">Close</Button>
        <Button v-if="!readOnly" @click="saveYeastCalc">Save</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
