<script setup lang="ts">
/**
 * Style comparison card for the batch planning phase (#20).
 *
 * Presentational: renders ABV/IBU/OG/colour bars comparing the recipe's vitals
 * against the selected style's ranges. Extracted from the oversized
 * BatchPlanningPhase.vue (#66) — it takes its data via props and emits a single
 * `openSelector` event when the style chip is clicked.
 *
 * `figures` names the bars to draw; all four when not given. A cider has no
 * bitterness and no colour, so its batch page asks for ABV and OG only
 * (lib/beverageTypes.ts).
 */
import { computed } from 'vue'
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { fullSrmGradient } from '@/composables/beerStyleColour'
import { colourUnitLabel, useColourUnit } from '@/composables/useColourUnit'
import { ebcToSrm, storedColourIn } from '@/lib/colour'
import { styleBar, type StyleBar } from '@/lib/styleBar'
import type { RecipeStats, StyleGuide } from '@/composables/useBatchStylePicker'

type StyleFigure = 'abv' | 'ibu' | 'og' | 'colour'

const props = withDefaults(
  defineProps<{
    recipeStats: RecipeStats
    styleGuide: Pick<StyleGuide, 'abv' | 'ibu' | 'og'>
    styleName: string
    /** A viewer: the style is shown, not picked (#628). */
    readOnly?: boolean
    /** The card's icon: the drink's own. */
    icon?: string
    /** The bars to draw. */
    figures?: readonly StyleFigure[]
    /** What to know about these figures, under the bars. */
    note?: string | null
  }>(),
  { icon: 'mdi:beer', figures: () => ['abv', 'ibu', 'og', 'colour'], note: null }
)
const shows = (figure: StyleFigure) => props.figures.includes(figure)

defineEmits<{ (e: 'openSelector'): void }>()

const abvBar = computed(() => styleBar(props.recipeStats.abv, props.styleGuide.abv, [0, 15]))
const ibuBar = computed(() => styleBar(props.recipeStats.ibu, props.styleGuide.ibu, [0, 100]))
const ogBar = computed(() => styleBar(props.recipeStats.og || null, props.styleGuide.og, [1.03, 1.1]))
const bandStyle = (band: NonNullable<StyleBar['band']>) => ({ left: `${band.left}%`, width: `${band.width}%` })

// The colour bar is the beer scale itself, 1 to 40 SRM: the marker goes on the
// colour the beer has. `recipeStats.color` is EBC; the card shows the unit
// chosen in Settings (#412).
const LIGHTEST = 1
const DARKEST = 40
const colourUnit = useColourUnit()
const inUnit = (srm: number | null) => storedColourIn(srm, colourUnit.value)?.toFixed(0) ?? '—'
const colourText = computed(() => {
  const { color } = props.recipeStats
  return inUnit(color == null ? null : ebcToSrm(color))
})
const colourMarker = computed(() => {
  const { color } = props.recipeStats
  return color == null ? null : ((ebcToSrm(color) - LIGHTEST) / (DARKEST - LIGHTEST)) * 100
})

/** The marker is 8 px wide, on its figure and whole at both ends of the bar. */
const markerStyle = (percent: number) => ({
  left: `calc(${Math.min(Math.max(percent, 1), 99)}% - 4px)`,
})
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon :name="icon" class="h-5 w-5 text-primary" />
          Style
        </CardTitle>
        <Badge v-if="readOnly" variant="outline" class="text-xs">
          {{ styleName }}
        </Badge>
        <button
          v-else
          class="flex items-center gap-2 px-2 py-1 pointer-coarse:min-h-10 rounded-md hover:bg-muted transition-colors cursor-pointer"
          @click="$emit('openSelector')"
        >
          <Badge variant="outline" class="text-xs">
            {{ styleName }}
          </Badge>
          <Icon name="lucide:chevron-right" class="h-4 w-4 text-muted-foreground" />
        </button>
      </div>
    </CardHeader>
    <CardContent class="space-y-2">
      <!-- ABV -->
      <div v-if="shows('abv')" class="flex items-center gap-2">
        <span class="text-sm text-muted-foreground w-10">ABV</span>
        <div class="relative flex-1 h-5 bg-muted rounded overflow-hidden">
          <div
            v-if="abvBar.band"
            data-testid="style-band-abv"
            class="absolute h-full bg-yeast/60"
            :style="bandStyle(abvBar.band)"
          ></div>
          <div
            v-if="abvBar.marker != null"
            data-testid="style-marker-abv"
            class="absolute w-2 h-full bg-yeast rounded-sm shadow-md"
            :style="markerStyle(abvBar.marker)"
          ></div>
          <span v-if="styleGuide.abv?.min != null" class="absolute left-1 top-0.5 text-[10px] font-medium text-muted-foreground">{{ styleGuide.abv.min.toFixed(1) }}%</span>
          <span v-if="styleGuide.abv?.max != null" class="absolute right-1 top-0.5 text-[10px] font-medium text-muted-foreground">{{ styleGuide.abv.max.toFixed(1) }}%</span>
        </div>
        <span class="text-sm font-semibold w-14 text-right">{{ recipeStats.abv == null ? '—' : `${recipeStats.abv}%` }}</span>
      </div>

      <!-- IBU -->
      <div v-if="shows('ibu')" class="flex items-center gap-2">
        <span class="text-sm text-muted-foreground w-10">IBU</span>
        <div class="relative flex-1 h-5 bg-muted rounded overflow-hidden">
          <div
            v-if="ibuBar.band"
            data-testid="style-band-ibu"
            class="absolute h-full bg-hop/60"
            :style="bandStyle(ibuBar.band)"
          ></div>
          <div
            v-if="ibuBar.marker != null"
            data-testid="style-marker-ibu"
            class="absolute w-2 h-full bg-hop rounded-sm shadow-md"
            :style="markerStyle(ibuBar.marker)"
          ></div>
          <span v-if="styleGuide.ibu?.min != null" class="absolute left-1 top-0.5 text-[10px] font-medium text-muted-foreground">{{ styleGuide.ibu.min }}</span>
          <span v-if="styleGuide.ibu?.max != null" class="absolute right-1 top-0.5 text-[10px] font-medium text-muted-foreground">{{ styleGuide.ibu.max }}</span>
        </div>
        <span class="text-sm font-semibold w-14 text-right">{{ recipeStats.ibu ?? '—' }}</span>
      </div>

      <!-- OG -->
      <div v-if="shows('og')" class="flex items-center gap-2">
        <span class="text-sm text-muted-foreground w-10">OG</span>
        <div class="relative flex-1 h-5 bg-muted rounded overflow-hidden">
          <div
            v-if="ogBar.band"
            data-testid="style-band-og"
            class="absolute h-full bg-malt/60"
            :style="bandStyle(ogBar.band)"
          ></div>
          <div
            v-if="ogBar.marker != null"
            data-testid="style-marker-og"
            class="absolute w-2 h-full bg-malt rounded-sm shadow-md"
            :style="markerStyle(ogBar.marker)"
          ></div>
          <span v-if="styleGuide.og?.min != null" class="absolute left-1 top-0.5 text-[10px] font-medium text-muted-foreground">{{ styleGuide.og.min.toFixed(3) }}</span>
          <span v-if="styleGuide.og?.max != null" class="absolute right-1 top-0.5 text-[10px] font-medium text-muted-foreground">{{ styleGuide.og.max.toFixed(3) }}</span>
        </div>
        <span class="text-sm font-semibold w-14 text-right" data-testid="style-value-og">{{ recipeStats.og == null ? '—' : recipeStats.og.toFixed(3) }}</span>
      </div>

      <!-- Colour, in the brewer's unit -->
      <div v-if="shows('colour')" class="flex items-center gap-2">
        <span class="text-sm text-muted-foreground w-10">{{ colourUnitLabel(colourUnit) }}</span>
        <div
          class="relative flex-1 h-5 rounded overflow-hidden"
          :style="{ background: fullSrmGradient() }"
        >
          <div
            v-if="colourMarker != null"
            data-testid="style-marker-colour"
            class="absolute w-2 h-full bg-[#fffdf8] rounded-sm shadow-md border border-[#1d1206]"
            :style="markerStyle(colourMarker)"
          ></div>
          <span class="absolute left-1 top-0.5 text-[10px] font-medium text-[#1d1206]">{{ inUnit(LIGHTEST) }}</span>
          <span class="absolute right-1 top-0.5 text-[10px] font-medium text-[#fffdf8]">{{ inUnit(DARKEST) }}+</span>
        </div>
        <span class="text-sm font-semibold w-14 text-right">{{ colourText }}</span>
      </div>
      <p v-if="note" class="pt-1 text-sm text-muted-foreground" data-testid="style-figures-note">{{ note }}</p>
    </CardContent>
  </Card>
</template>
