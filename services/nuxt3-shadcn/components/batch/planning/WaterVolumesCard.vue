<script setup lang="ts">
/**
 * The Water card in the top row of the planning phase (#22): mash, sparge
 * and total water, and the loss parameters they come from.
 *
 * Extracted from BatchPlanningPhase.vue (#66). Presentational: the sums and
 * the save live in `useBatchWaterVolumes`, which the parent owns. Every field
 * is a `v-model`; `commit` fires when a changed box is left.
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { decimalMark } from '@/lib/numbers'

/** Where each loss figure came from (#457), e.g. "measured over 3 brews". */
interface LossSources {
  grainAbsorption?: { label: string }
  evapRate?: { label: string }
  trubLoss?: { label: string }
  /** What stays in the mash tun (#310): added in litres, or in the measured absorption. */
  mashTunLoss?: { litres: number; measured: boolean }
}

defineProps<{
  /** Whose the figures are (`waterNote` of `useBatchWaterVolumes`). */
  note: { typed: 'litres' | 'losses' | null; saved: boolean; typedForL: number | null; sizeMissing: boolean }
  /** The batch's equipment could not be loaded, so its losses are not known (#358). */
  equipmentFailed?: boolean
  /** The recipe has no boil time: an hour is counted. */
  boilAssumed?: boolean
  /** Litres; null while the total is not known. */
  estimatedFinalVolume: string | null
  sources?: LossSources
  /** A viewer: the figures are shown, not changed. */
  readOnly?: boolean
}>()

const mashWater = defineModel<number | null>('mashWater', { required: true })
const spargeWater = defineModel<number | null>('spargeWater', { required: true })
const totalWater = defineModel<number | null>('totalWater', { required: true })
const mashThickness = defineModel<number | null>('mashThickness', { required: true })
const grainAbsorption = defineModel<number | null>('grainAbsorption', { required: true })
const evapRate = defineModel<number | null>('evapRate', { required: true })
const trubLoss = defineModel<number | null>('trubLoss', { required: true })

const emit = defineEmits<{
  /** A changed box was left. */
  commit: []
  reset: []
}>()
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="mdi:water" class="h-5 w-5 text-water" />
          Water
        </CardTitle>
        <div class="flex items-center gap-2">
          <TooltipProvider :delay-duration="100">
            <Tooltip>
              <TooltipTrigger as-child>
                <button aria-label="About: Water" type="button" class="inline-flex items-center justify-center pointer-coarse:min-h-10 pointer-coarse:min-w-10">
                  <Icon name="mdi:information-outline" class="h-4 w-4 text-muted-foreground cursor-help" />
                </button>
              </TooltipTrigger>
              <TooltipContent side="left" class="max-w-xs">
                <p class="text-xs">Total water &gt; batch size because of grain absorption (~1L/kg), boil evaporation, and equipment losses.</p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
          <Button
            v-if="note.typed && !readOnly"
            variant="ghost"
            size="sm"
            class="h-6 px-2 text-xs"
            @click="emit('reset')"
          >
            <Icon name="mdi:refresh" class="h-3 w-3 mr-1" />
            Reset
          </Button>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <TooltipProvider :delay-duration="100">
      <!-- A box's `change` bubbles here when it is left. -->
      <div class="space-y-3" @change="emit('commit')">
        <!-- Mash Water -->
        <div class="flex items-center justify-between gap-2">
          <span class="text-sm text-muted-foreground flex items-center gap-1">
            Mash Water
            <Tooltip>
              <TooltipTrigger as-child>
                <button aria-label="About: Mash Water" type="button" class="relative inline-flex pointer-coarse:after:absolute pointer-coarse:after:-inset-3.5">
                  <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                </button>
              </TooltipTrigger>
              <TooltipContent>
                <p class="text-xs">Water for mashing = grain weight × mash thickness</p>
              </TooltipContent>
            </Tooltip>
          </span>
          <div class="flex items-center gap-1">
            <Input
              v-model.number="mashWater"
              aria-label="Mash Water"
              type="number"
              step="0.5"
              min="0"
              class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
              :disabled="readOnly"
            />
            <span class="text-sm text-muted-foreground w-6 text-right">L</span>
          </div>
        </div>

        <!-- Sparge Water -->
        <div class="flex items-center justify-between gap-2">
          <span class="text-sm text-muted-foreground flex items-center gap-1">
            Sparge Water
            <Tooltip>
              <TooltipTrigger as-child>
                <button aria-label="About: Sparge Water" type="button" class="relative inline-flex pointer-coarse:after:absolute pointer-coarse:after:-inset-3.5">
                  <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                </button>
              </TooltipTrigger>
              <TooltipContent>
                <p class="text-xs">Water to rinse sugars from grains after mashing (heat to 78°C)</p>
              </TooltipContent>
            </Tooltip>
          </span>
          <div class="flex items-center gap-1">
            <Input
              v-model.number="spargeWater"
              aria-label="Sparge Water"
              type="number"
              step="0.5"
              min="0"
              class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
              :disabled="readOnly"
            />
            <span class="text-sm text-muted-foreground w-6 text-right">L</span>
          </div>
        </div>

        <!-- Total Water -->
        <div class="flex items-center justify-between gap-2 pt-2 border-t">
          <span class="text-sm font-semibold text-water flex items-center gap-1">
            Total Water
            <Tooltip>
              <TooltipTrigger as-child>
                <button aria-label="About: Total Water" type="button" class="relative inline-flex pointer-coarse:after:absolute pointer-coarse:after:-inset-3.5">
                  <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                </button>
              </TooltipTrigger>
              <TooltipContent class="max-w-xs">
                <p class="text-xs">Mash + Sparge water. Exceeds batch size due to grain absorption, evaporation, and trub loss.</p>
              </TooltipContent>
            </Tooltip>
          </span>
          <div class="flex items-center gap-1">
            <Input
              v-model.number="totalWater"
              aria-label="Total Water"
              type="number"
              step="0.5"
              min="0"
              class="h-8 w-24 text-sm text-right font-semibold bg-water/10 border-water/40 [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
              :disabled="readOnly"
            />
            <span class="text-sm font-semibold text-water w-6 text-right">L</span>
          </div>
        </div>

        <div class="space-y-1 text-xs text-muted-foreground" data-testid="water-note">
          <p v-if="note.sizeMissing">This batch has no size yet. Enter one above to work out the water.</p>
          <p v-if="equipmentFailed" class="text-warn">Your equipment could not be loaded. Without its losses the sparge and total water cannot be worked out.</p>
          <p v-if="boilAssumed" class="text-warn">The recipe has no boil time, so 60 min is counted.</p>
          <p v-if="note.typedForL" class="text-warn">
            You typed the litres for {{ decimalMark(note.typedForL) }} L. Check them, or press Reset to work them out again.
          </p>
          <p v-if="note.typed && !note.saved">Your figures are not saved yet.</p>
          <p v-else-if="note.typed === 'litres'">Your own litres, saved with the batch. The rest is worked out around them.</p>
          <p v-else-if="note.typed === 'losses'">Worked out from the grain, the batch size and your figures below, which are saved with the batch.</p>
          <p v-else-if="!note.sizeMissing && !equipmentFailed">Worked out from the grain, the batch size and the figures below. Type over one to use your own.</p>
        </div>

        <!-- Water Breakdown Info - Editable -->
        <div class="pt-3 border-t space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <span class="text-sm text-muted-foreground">Mash Thickness</span>
            <div class="ml-auto flex items-center gap-1">
              <Input
                v-model.number="mashThickness"
                aria-label="Mash Thickness"
                type="number"
                step="0.1"
                min="0.1"
                max="50"
                class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                :disabled="readOnly"
              />
              <span class="text-sm text-muted-foreground w-10 text-right">L/kg</span>
            </div>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <span class="flex flex-col">
              <span class="text-sm text-muted-foreground">Grain Absorption</span>
              <span
                v-if="sources?.grainAbsorption"
                class="text-[10px] text-muted-foreground/80 dark:text-muted-foreground"
                data-testid="loss-source-grain-absorption"
              >{{ sources.grainAbsorption.label }}</span>
              <span
                v-if="sources?.mashTunLoss?.measured"
                class="text-[10px] text-muted-foreground/80 dark:text-muted-foreground"
                data-testid="mash-tun-loss-measured"
              >with what stays in the mash tun</span>
            </span>
            <div class="ml-auto flex items-center gap-1">
              <Input
                v-model.number="grainAbsorption"
                aria-label="Grain Absorption"
                type="number"
                step="0.1"
                min="0"
                class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                :disabled="readOnly"
              />
              <span class="text-sm text-muted-foreground w-10 text-right">L/kg</span>
            </div>
          </div>
          <!-- Set on the equipment profile, so shown and not typed here (#310). -->
          <div
            v-if="sources?.mashTunLoss?.litres"
            class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1"
            data-testid="mash-tun-loss"
          >
            <span class="flex flex-col">
              <span class="text-sm text-muted-foreground">Left in the mash tun</span>
              <span class="text-[10px] text-muted-foreground/80 dark:text-muted-foreground">from the equipment profile, added to the water</span>
            </span>
            <div class="ml-auto flex items-center gap-1">
              <span class="w-24 px-3 text-right text-sm">{{ sources.mashTunLoss.litres }}</span>
              <span class="text-sm text-muted-foreground w-10 text-right">L</span>
            </div>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <span class="flex flex-col">
              <span class="text-sm text-muted-foreground flex items-center gap-1">
                Boil Evaporation
                <Tooltip>
                  <TooltipTrigger as-child>
                    <button aria-label="About: Boil Evaporation" type="button" class="relative inline-flex pointer-coarse:after:absolute pointer-coarse:after:-inset-3.5">
                      <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent class="max-w-xs">
                    <p class="text-xs">Per hour, as a share of the pre-boil volume: the same way a brew day measures it.</p>
                  </TooltipContent>
                </Tooltip>
              </span>
              <span
                v-if="sources?.evapRate"
                class="text-[10px] text-muted-foreground/80 dark:text-muted-foreground"
                data-testid="loss-source-evap-rate"
              >{{ sources.evapRate.label }}</span>
            </span>
            <div class="ml-auto flex items-center gap-1">
              <Input
                v-model.number="evapRate"
                aria-label="Boil Evaporation"
                type="number"
                step="1"
                min="0"
                max="30"
                class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                :disabled="readOnly"
              />
              <span class="text-sm text-muted-foreground w-10 text-right">%/hr</span>
            </div>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <span class="flex flex-col">
              <span class="text-sm text-muted-foreground">Trub/Losses</span>
              <span
                v-if="sources?.trubLoss"
                class="text-[10px] text-muted-foreground/80 dark:text-muted-foreground"
                data-testid="loss-source-trub-loss"
              >{{ sources.trubLoss.label }}</span>
            </span>
            <div class="ml-auto flex items-center gap-1">
              <Input
                v-model.number="trubLoss"
                aria-label="Trub/Losses"
                type="number"
                step="0.5"
                min="0"
                class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                :disabled="readOnly"
              />
              <span class="text-sm text-muted-foreground w-10 text-right">L</span>
            </div>
          </div>
          <div class="flex justify-between font-medium pt-1 border-t text-sm">
            <span class="text-muted-foreground">→ Final in Fermenter:</span>
            <span class="text-water">{{ estimatedFinalVolume === null ? '—' : `~${decimalMark(estimatedFinalVolume)}L` }}</span>
          </div>
        </div>
      </div>
      </TooltipProvider>
    </CardContent>
  </Card>
</template>
