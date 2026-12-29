/**
 * Which style the planning card's style picker starts on (#239).
 *
 * The server sends `batch.recipe.style_id` (`BatchRecipeRef`). The picker also
 * reads a legacy `recipe.style`, a name or a `{ id }` object, that the server
 * no longer sends. Typing the batch showed that the `{ id }` fallback could
 * never work: scoring every style called `recipe.style.toLowerCase()` first,
 * which throws on an object, so the load failed and nothing was selected.
 *
 * How well each style fits is the server's answer, the one the recipe page
 * shows (#465).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { computed, nextTick, ref } from 'vue'
import { useBatchStylePicker, type RecipeStats, type StylePickerBatch } from '@/composables/useBatchStylePicker'

const STYLES = [
  { id: 1, name: 'American IPA', guideline_source_id: 1, abv_min: 5.5, abv_max: 7.5 },
  { id: 2, name: 'Irish Red Ale', guideline_source_id: 1, abv_min: 3.8, abv_max: 5 },
  { id: 3, name: 'Dry Stout', guideline_source_id: 1, abv_min: 4, abv_max: 5 },
]

/** What the server answers about a beer of 5 %, unless a test says otherwise. */
let matches: { style: { id: number }; overall_match: number; confidence_score: number }[]
const match = (id: number, confidence_score: number) => ({ style: { id }, overall_match: 99, confidence_score })
let asked: string[]

const answer = (body: unknown) =>
  ({ ok: true, json: async () => body }) as unknown as Response

const FIGURES: RecipeStats = { abv: 5, ibu: 20, og: 1.05, fg: 1.012, color: 20 }
const NONE: RecipeStats = { abv: null, ibu: null, og: null, fg: null, color: null }

const picker = (batch: StylePickerBatch, stats = FIGURES) =>
  useBatchStylePicker(
    ref(batch),
    computed(() => stats),
    () => {},
    (path) => `/api${path}`
  )

beforeEach(() => {
  localStorage.clear()
  matches = [match(2, 88), match(3, 80), match(1, 41)]
  asked = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      asked.push(url)
      if (url.includes('match-detailed')) return answer(matches)
      return answer(url.includes('style-guideline-sources') ? [{ id: 1, name: 'BJCP', is_active: true }] : STYLES)
    })
  )
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the style the picker starts on', () => {
  it("is the recipe's stored style_id, as the server sends it", async () => {
    const p = picker({ recipe: { style_id: 3 } })
    await p.fetchStyles()
    expect(p.selectedStyle.value?.id).toBe(3)
  })

  it('is matched by name from a legacy style name', async () => {
    const p = picker({ recipe: { style: 'Irish Red' } })
    await p.fetchStyles()
    expect(p.selectedStyle.value?.id).toBe(2)
  })

  it('is the id of a legacy { id } style (the load used to throw on it)', async () => {
    const p = picker({ recipe: { style: { id: 2 } } })
    await p.fetchStyles()
    expect(p.allStyles.value).toHaveLength(3)
    expect(p.selectedStyle.value?.id).toBe(2)
  })

  it('is the best-scored style when the recipe names none', async () => {
    const p = picker({ recipe: {} })
    await p.fetchStyles()
    expect(p.allStyles.value).toHaveLength(3)
    expect(p.selectedStyle.value?.id).toBe(p.allStyles.value[0].id)
  })
})

describe('a recipe without figures (#229)', () => {
  it('is compared with nothing: no score, and no style picked for it', async () => {
    const p = picker({ recipe: {} }, NONE)
    await p.fetchStyles()
    expect(p.allStyles.value.map((style) => style.matchScore)).toEqual([undefined, undefined, undefined])
    expect(p.selectedStyle.value).toBeNull()
    expect(p.styleGuide.value).toEqual(NONE)
  })

  it('keeps the style it was given, with the ranges that style states', async () => {
    const p = picker({ recipe: { style_id: 3 } }, NONE)
    await p.fetchStyles()
    expect(p.selectedStyle.value?.id).toBe(3)
    expect(p.styleGuide.value).toEqual({ ...NONE, abv: { min: 4, max: 5 } })
  })

  it('is not even asked about', async () => {
    await picker({ recipe: {} }, NONE).fetchStyles()
    expect(asked.some((url) => url.includes('match-detailed'))).toBe(false)
  })
})

describe('how well each style fits (#465)', () => {
  it('is asked with every figure, the colour, the character and the own style, and shown best first', async () => {
    const p = picker({ recipe: { style_id: 3 }, inventory_fermentables: [{ name: 'Roasted Barley' }] })
    await p.fetchStyles()
    const question = new URL(asked.find((url) => url.includes('match-detailed'))!, 'http://x').searchParams
    expect(Object.fromEntries(question)).toEqual({
      og: '1.05', fg: '1.012', abv: '5', ibu: '20', ebc: '20',
      declared_style_id: '3', character_signals: 'roast', beverage_type: 'beer', limit: '1000',
    })
    expect(p.allStyles.value.map((style) => [style.name, style.matchScore])).toEqual([
      ['Irish Red Ale', 88], ['Dry Stout', 80], ['American IPA', 41],
    ])
    expect(p.selectedStyle.value?.matchScore).toBe(80)
  })

  it('is asked again when a figure of the beer changes, and only then', async () => {
    const stats = ref(FIGURES)
    const batch = ref<StylePickerBatch>({ recipe: { style_id: 3 } })
    const p = useBatchStylePicker(batch, computed(() => stats.value), () => {}, (path) => path)
    await p.fetchStyles()
    const times = () => asked.filter((url) => url.includes('match-detailed')).length
    batch.value = { recipe: { style_id: 3 } }
    await flushPromises()
    expect(times()).toBe(1)

    matches = [match(1, 90), match(2, 60), match(3, 20)]
    stats.value = { ...FIGURES, ibu: 60 }
    await flushPromises()
    expect(times()).toBe(2)
    expect(p.allStyles.value[0]!.name).toBe('American IPA')
    expect(p.selectedStyle.value).toMatchObject({ id: 3, matchScore: 20 })
  })

  it('has no figure when the server does not answer', async () => {
    vi.mocked(fetch).mockImplementation(async (url) => {
      if (String(url).includes('match-detailed')) throw new TypeError('offline')
      return answer(String(url).includes('sources') ? [] : STYLES)
    })
    const p = picker({ recipe: {} })
    await p.fetchStyles()
    expect(p.allStyles.value.map((style) => style.matchScore)).toEqual([undefined, undefined, undefined])
    expect(p.selectedStyle.value).toBeNull()
  })
})

describe('the style tapped in the open window (#415)', () => {
  it('is the batch\'s own only once it is confirmed', async () => {
    const batch = ref<StylePickerBatch>({ recipe: { style_id: 3 } })
    const saved = vi.fn()
    const p = useBatchStylePicker(batch, computed(() => FIGURES), saved, (path) => path)
    await p.fetchStyles()

    p.openStyleSelector()
    p.selectStyle(STYLES[0] as never)
    expect(p.pickedStyle.value?.id).toBe(1)
    expect(p.selectedStyle.value?.id).toBe(3)
    p.styleDialogOpen.value = false
    expect(p.styleGuide.value.abv).toEqual({ min: 4, max: 5 })

    p.openStyleSelector()
    expect(p.pickedStyle.value?.id).toBe(3)
    p.selectStyle(STYLES[0] as never)
    p.confirmStyleSelection()
    expect(saved).toHaveBeenCalledWith({ style_id: 1 })
    expect(p.selectedStyle.value?.id).toBe(1)

    // Refused: the batch says so by having its own again (#352).
    batch.value = { recipe: { style_id: 1 } }
    await nextTick()
    batch.value = { recipe: { style_id: 3 } }
    await nextTick()
    expect(p.selectedStyle.value?.id).toBe(3)
  })
})
