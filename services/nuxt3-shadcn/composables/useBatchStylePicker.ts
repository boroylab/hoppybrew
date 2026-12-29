/**
 * The beer style a batch is compared against (#20), and the shared state of
 * the style picker.
 *
 * Extracted from `BatchPlanningPhase.vue` (#66) with no change in behaviour.
 * What lives here is what more than one piece reads: the scored style list,
 * the guideline sources and which of them are switched on, the selected style
 * (the comparison card shows it; the picker highlights it) and the style guide
 * ranges derived from it. The picker's own state -- search box, hover preview,
 * keyboard highlight -- lives in `StylePickerDialog.vue`.
 *
 * The parent still calls `fetchStyles` from its `onMounted`, as before.
 */
import { computed, ref, watch, type ComputedRef, type Ref } from 'vue'
import type { BeerStyle } from '~/types/beer-style'
import { DEFAULT_BEVERAGE_TYPE, beverageTypeOf } from '~/lib/beverageTypes'
import type { StyleLimits } from '~/lib/styleBar'
import { matchFigure, styleMatchPath } from '~/lib/styleMatch'
import { detectRecipeCharacter } from '@/composables/useRecipeCharacter'
import { useLatestRequest } from '@/composables/useLatestRequest'

export interface GuidelineSource {
  id: number
  name: string
  abbreviation: string
  year: number
  is_active: boolean
}

// BeerStyle is imported from ~/types/beer-style (single source of truth).
// `matchScore` is the server's match with this beer (`lib/styleMatch.ts`), not part of
// the backend BeerStyle contract (drift, not a feature) — kept as a local
// augmentation rather than polluting the canonical domain type.
export type ScoredBeerStyle = BeerStyle & { matchScore?: number }

/**
 * The fields of the batch the picker reads (#239). `recipe.style_id` is what
 * the server sends (`BatchRecipeRef`). `recipe.style` is a legacy shape, a
 * name or a `{ id }` object, that the server no longer sends; it is still
 * read as a fallback, exactly as before.
 */
export interface StylePickerBatch {
  recipe?: {
    style_id?: number | string | null
    style?: unknown
  } | null
  inventory_fermentables?: { name: string }[]
  inventory_yeasts?: { name: string }[]
  inventory_miscs?: { name: string }[]
}

/** `recipe.style`'s id when it is the legacy `{ id }` object. */
const legacyStyleId = (style: unknown): unknown =>
  typeof style === 'object' && style !== null && 'id' in style ? style.id : undefined

/** The recipe figures a style is scored against; null for one the recipe does not have. */
export interface RecipeStats {
  abv: number | null
  ibu: number | null
  og: number | null
  fg: number | null
  color: number | null
}

/** The chosen style's ranges; null for one the style does not state. */
export type StyleGuide = Record<keyof RecipeStats, StyleLimits | null>

const range = (min: number | null | undefined, max: number | null | undefined): StyleLimits | null =>
  min == null && max == null ? null : { min: min ?? null, max: max ?? null }

export function useBatchStylePicker(
  batch: Ref<StylePickerBatch>,
  recipeStats: ComputedRef<RecipeStats>,
  onConfirm: (payload: { style_id: number }) => void,
  buildUrl: (path: string) => string,
  /** The batch's `beverage_type`; none is a beer. */
  beverageType: () => string | null | undefined = () => undefined
) {
  // A beer is offered every style and scored as it always was. Another drink
  // is offered its own styles only (`GET /beer-styles?beverage_type=`), and
  // the "this is a beer, not a cider style" gate below does not apply to it.
  const otherDrink = () => {
    const type = beverageTypeOf(beverageType())
    return type === DEFAULT_BEVERAGE_TYPE ? null : type
  }

  // Style selection state
  const styleDialogOpen = ref(false)

  const allStyles         = ref<ScoredBeerStyle[]>([])
  const guidelineSources  = ref<GuidelineSource[]>([])
  const activeSourceIds   = ref<Set<number>>(new Set())
  const loadingStyles = ref(false)
  const selectedStyle = ref<ScoredBeerStyle | null>(null)
  /** The style tapped in the open window: the batch's own only once it is confirmed (#415). */
  const pickedStyle = ref<ScoredBeerStyle | null>(null)

  // The selected style's own ranges. Without a style there are none.
  const styleGuide = computed<StyleGuide>(() => {
    const style = selectedStyle.value
    return {
      abv: range(style?.abv_min, style?.abv_max),
      ibu: range(style?.ibu_min, style?.ibu_max),
      og: range(style?.og_min, style?.og_max),
      fg: range(style?.fg_min, style?.fg_max),
      color: range(style?.color_min_ebc, style?.color_max_ebc),
    }
  })

  // Style selection functions
  async function fetchStyles() {
    loadingStyles.value = true
    try {
      // Load guideline sources first so we can initialise active set
      const srcResp = await fetch(buildUrl('/style-guideline-sources'))
      if (srcResp.ok) {
        guidelineSources.value = await srcResp.json()
        // Restore saved selection from localStorage, default = all active sources
        const savedKey = 'styleSourceFilter'
        const saved = localStorage.getItem(savedKey)
        if (saved) {
          try { activeSourceIds.value = new Set(JSON.parse(saved)) } catch {}
        }
        if (activeSourceIds.value.size === 0) {
          activeSourceIds.value = new Set(
            guidelineSources.value.filter(s => s.is_active).map(s => s.id)
          )
        }
      }

      const drink = otherDrink()
      const response = await fetch(
        buildUrl(`/beer-styles?limit=1000${drink ? `&beverage_type=${drink}` : ''}`)
      )
      if (response.ok) {
        const styles = await response.json()
        allStyles.value = styles
        await scoreStyles()
        showBatchStyle()
      }
    } catch (error) {
      console.error('Failed to fetch styles:', error)
    } finally {
      loadingStyles.value = false
    }
  }

  /** Select the batch's own style, or the nearest one. */
  function showBatchStyle() {
    selectedStyle.value = null
    // Prefer an explicitly chosen/stored style_id (persists across refresh).
    const storedStyleIdRaw =
      batch.value.recipe?.style_id ?? legacyStyleId(batch.value.recipe?.style) ?? null
    const storedStyleId =
      storedStyleIdRaw == null ? null : Number(storedStyleIdRaw)
    if (storedStyleId != null && Number.isFinite(storedStyleId)) {
      selectedStyle.value =
        allStyles.value.find((s) => s.id === storedStyleId) || null
    }

    // Fallback: try to match by style name if present (legacy).
    if (!selectedStyle.value && batch.value.recipe?.style) {
      const recipeStyle = String(batch.value.recipe.style).toLowerCase()
      const matchingStyle = allStyles.value.find(
        (s) =>
          s.name.toLowerCase().includes(recipeStyle) ||
          recipeStyle.includes(s.name.toLowerCase())
      )
      if (matchingStyle) {
        selectedStyle.value = matchingStyle
      }
    }

    // Final fallback: select top match by score, if there was anything to
    // compare: a recipe without figures is like no style more than another.
    if (!selectedStyle.value && allStyles.value[0]?.matchScore != null) {
      selectedStyle.value = allStyles.value[0]
    }
    // A style tapped in the open window stays tapped.
    if (!styleDialogOpen.value || !pickedStyle.value) pickedStyle.value = selectedStyle.value
  }

  /** Every style at once: there are some 500 when all guidelines are loaded. */
  const matchPath = computed(() => {
    const beer = batch.value
    const { color, ...figures } = recipeStats.value
    return styleMatchPath({
      ...figures,
      ebc: color,
      styleId: Number(beer?.recipe?.style_id) || null,
      character: otherDrink() ? [] : detectRecipeCharacter({
        fermentables: beer?.inventory_fermentables, yeasts: beer?.inventory_yeasts, miscs: beer?.inventory_miscs,
      }),
      beverageType: beverageTypeOf(beverageType()),
    }, 1000)
  })
  const latestScores = useLatestRequest()

  /** The same match the recipe page shows, best first; styles without one keep their order below. */
  async function scoreStyles() {
    const path = matchPath.value
    const { value: matches, stale } = await latestScores.run(async () => {
      if (!path) return []
      const response = await fetch(buildUrl(path)).catch(() => null)
      return response?.ok ? await response.json() as { style: { id: number }; overall_match: number; confidence_score?: number }[] : []
    })
    if (stale) return
    const scores = new Map(matches.map((match) => [match.style?.id, matchFigure(match)]))
    allStyles.value = allStyles.value
      .map((style) => ({ ...style, matchScore: scores.get(style.id) }))
      .sort((a, b) => (b.matchScore ?? -1) - (a.matchScore ?? -1))
    const scored = (style: ScoredBeerStyle | null) => allStyles.value.find((one) => one.id === style?.id) ?? style
    selectedStyle.value = scored(selectedStyle.value)
    pickedStyle.value = scored(pickedStyle.value)
  }

  // Another figure, malt or style is another match.
  watch(matchPath, () => (allStyles.value.length ? scoreStyles() : undefined))

  // Chosen on another device, or refused and back to the one before (#352).
  watch(() => batch.value?.recipe?.style_id, () => showBatchStyle())

  function openStyleSelector() {
    pickedStyle.value = selectedStyle.value
    styleDialogOpen.value = true
  }

  function selectStyle(style: BeerStyle) {
    pickedStyle.value = style
  }

  function confirmStyleSelection() {
    styleDialogOpen.value = false
    // Emit event to update batch with selected style
    if (pickedStyle.value) {
      selectedStyle.value = pickedStyle.value
      onConfirm({ style_id: selectedStyle.value.id })
    }
  }

  function toggleSource(id: number) {
    const next = new Set(activeSourceIds.value)
    if (next.has(id)) {
      next.delete(id)
    } else {
      next.add(id)
    }
    activeSourceIds.value = next
    try { localStorage.setItem('styleSourceFilter', JSON.stringify([...next])) } catch {}
  }

  return {
    styleDialogOpen,
    allStyles,
    guidelineSources,
    activeSourceIds,
    loadingStyles,
    selectedStyle,
    pickedStyle,
    styleGuide,
    fetchStyles,
    openStyleSelector,
    selectStyle,
    confirmStyleSelection,
    toggleSource,
  }
}
