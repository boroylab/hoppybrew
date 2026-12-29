/**
 * The planning cards for a recipe without an OG, IBU or strength (#229): a
 * dash, no yeast count and no ranking of styles. The page once filled in an
 * IPA's figures and pitched yeast for them.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import HopsCard from '@/components/batch/planning/HopsCard.vue'
import StylePickerDialog from '@/components/batch/planning/StylePickerDialog.vue'
import YeastCard from '@/components/batch/planning/YeastCard.vue'
import { contractCase, installCalculatorApi } from '../utils/calculatorContract'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Dialog: slot, DialogContent: slot, DialogHeader: slot, DialogTitle: slot, DialogDescription: slot, DialogFooter: slot,
  DropdownMenu: slot, DropdownMenuTrigger: slot, DropdownMenuContent: slot, DropdownMenuLabel: slot,
  DropdownMenuSeparator: true, Icon: true,
}

// jsdom has no layout to scroll.
beforeAll(() => { Element.prototype.scrollIntoView = () => {} })

describe('the yeast card', () => {
  let api: ReturnType<typeof installCalculatorApi>
  beforeEach(() => {
    vi.useFakeTimers()
    api = installCalculatorApi()
  })
  afterEach(() => {
    localStorage.clear()
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })
  const settle = async () => {
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()
  }
  const mountCard = async (og: number | null, settings?: Record<string, unknown>, yeasts: unknown[] = [], batchSize = 20) => {
    const wrapper = mount(YeastCard, {
      props: { batch: { id: 4, inventory_yeasts: yeasts, yeast_calc_settings: settings } as never, batchSize, og },
      global: { stubs },
    })
    await settle()
    return wrapper
  }
  type Card = Awaited<ReturnType<typeof mountCard>>
  const read = (wrapper: Card, what: string) => wrapper.get(`[data-testid="batch-yeast-${what}"]`).text()

  it('counts cells, packs and the starter from the OG', async () => {
    const wrapper = await mountCard(1.05)
    // 1.050 is 12.4 °P: 0.75 x 20 L x 12.4 = 186 billion, two packs of 100.
    expect(['cells', 'packs', 'starter'].map((what) => read(wrapper, what))).toEqual(['186 billion', '2', '1.0 L'])
  })

  it('weighs dry yeast, whatever amount the recipe has (#261)', async () => {
    for (const amount of [11, 23]) {
      const lager = { id: 1, name: 'A lager yeast', type: 'Lager', form: 'Dry', amount, amount_is_weight: true }
      // Saved before #261: the 23 g taken for one pack.
      const wrapper = await mountCard(1.05, amount === 23 ? { volumeL: 20, og: 1.05, pitchRate: 1.5, viabilityPct: 100, cellsPerPackB: 460, useBatchValues: true } : undefined, [lager])
      expect(api.recorded.at(-1)?.body).toEqual(contractCase('yeast-batch-dry-lager').request)
      expect(['cells', 'grams', 'packs'].map((what) => read(wrapper, what))).toEqual(['372 billion', '21.4 g', '2'])
      expect(wrapper.find('[data-testid="batch-yeast-starter"]').exists()).toBe(false)
      expect(wrapper.find('#yc-pack').exists()).toBe(false)
    }
  })

  it('gives no count without an OG', async () => {
    const wrapper = await mountCard(null)
    expect(['cells', 'packs'].map((what) => read(wrapper, what))).toEqual(['-', '-'])
    expect((wrapper.get('#yc-og').element as HTMLInputElement).value).toBe('')
    expect(wrapper.text()).not.toContain('NaN')
    expect(api.recorded).toHaveLength(0)
  })

  it('gives no count for a batch without a size, until a volume is typed', async () => {
    const wrapper = await mountCard(1.05, undefined, [], 0)
    expect(['cells', 'packs'].map((what) => read(wrapper, what))).toEqual(['-', '-'])
    expect((wrapper.get('#yc-volume').element as HTMLInputElement).value).toBe('')
    await wrapper.get('#yc-volume').setValue('20')
    await settle()
    expect(read(wrapper, 'packs')).toBe('2')
  })

  it('does not take a made-up OG from settings saved before', async () => {
    const saved = { volumeL: 20, og: 1.05, pitchRate: 0.75, viabilityPct: 100, cellsPerPackB: 100, useBatchValues: true }
    expect(read(await mountCard(null, saved), 'packs')).toBe('-')
    // One the brewer typed counts.
    expect(read(await mountCard(null, { ...saved, useBatchValues: false }), 'packs')).toBe('2')
  })

  it('counts for an OG typed into the calculator, and forgets it with Use Batch Values', async () => {
    const wrapper = await mountCard(null)
    await wrapper.get('#yc-og').setValue('1.05')
    await settle()
    expect(read(wrapper, 'packs')).toBe('2')
    await wrapper.findAll('button').find((button) => button.text() === 'Use Batch Values')!.trigger('click')
    expect(read(wrapper, 'packs')).toBe('-')
  })

  it('goes back to the size of the batch with Use Batch Values', async () => {
    const wrapper = await mountCard(1.05)
    await wrapper.get('#yc-volume').setValue('40')
    await wrapper.findAll('button').find((button) => button.text() === 'Use Batch Values')!.trigger('click')
    await settle()
    expect((wrapper.get('#yc-volume').element as HTMLInputElement).value).toBe('20')
    expect(read(wrapper, 'packs')).toBe('2')
  })

  it('says when it counts for another size than the batch, or an old pack (#332)', async () => {
    const typed = { volumeL: 20, og: 1.05, pitchRate: 0.75, viabilityPct: 50, cellsPerPackB: 100, useBatchValues: false }
    const notes = (wrapper: Card) => wrapper.findAll('[data-testid="yeast-typed-note"]').map((note) => note.text())
    const wrapper = await mountCard(1.05, typed, [], 40)
    expect(notes(wrapper)).toHaveLength(2)
    expect(notes(wrapper)[0]).toMatch(/20 L.*40 L/)
    expect(notes(wrapper)[1]).toContain('50 %')
    await wrapper.findAll('button').find((button) => button.text() === 'Reset')!.trigger('click')
    expect(notes(wrapper)).toEqual([])
    // The same size and OG as the batch is nothing to mention; another OG is.
    expect(notes(await mountCard(1.05, { ...typed, viabilityPct: 100 }))).toEqual([])
    expect(notes(await mountCard(1.06, { ...typed, viabilityPct: 100 }))[0]).toMatch(/1\.050.*1\.060/)
  })

  it('counts for the size of the batch with the settings of the last brew (#332)', async () => {
    const wrapper = await mountCard(1.05, { pitchRate: 0.75, cellsPerPackB: 100 }, [], 40)
    // 1.050 is 12.4 °P: 0.75 x 40 L x 12.4 = 372 billion.
    expect(api.recorded.at(-1)?.body).toMatchObject({ volume_l: 40 })
    expect(wrapper.find('[data-testid="yeast-typed-note"]').exists()).toBe(false)
  })

  it('shows the one temperature a yeast has', async () => {
    const wrapper = await mountCard(1.05, undefined, [{ name: 'A', min_temperature: 25 }, { name: 'B', max_temperature: 15 }])
    expect(wrapper.text()).toContain('Min 25°C')
    expect(wrapper.text()).toContain('Max 15°C')
  })
})

describe('the hops card', () => {
  const ibu = (value: number | null) =>
    mount(HopsCard, { props: { rows: [], weight: 0, ibu: value, onOrderCount: 0 }, global: { stubs } }).text()

  it('has no IBU for each hop, which is not known (#460)', () => {
    const card = mount(HopsCard, { props: { rows: [], weight: 0, ibu: 30, onOrderCount: 0 }, global: { stubs } })
    expect(card.findAll('th').map((head) => head.text())).not.toContain('IBU')
    expect(card.text()).toMatch(/IBU:\s*30/)
  })

  it('has a dash for no IBU, and 0 for 0', () => {
    expect(ibu(null)).toMatch(/IBU:\s*—/)
    expect(ibu(0)).toMatch(/IBU:\s*0/)
  })
})

describe('the style picker', () => {
  const none = { abv: null, ibu: null, og: null, fg: null, color: null }
  const style = { id: 1, name: 'Pale Ale' }
  const text = (recipeStats: Record<string, number | null>, matchScore?: number) =>
    mount(StylePickerDialog, {
      props: {
        open: true, styles: [{ ...style, matchScore }], loading: false, guidelineSources: [],
        activeSourceIds: new Set<number>(), selectedStyle: null, recipeStats,
      } as never,
      global: { stubs },
    }).text()

  it('says that there is nothing to rank by', () => {
    expect(text(none)).toContain('Pale Ale')
    expect(text(none)).not.toMatch(/ranked|null|NaN|\?%/)
  })

  it('names the figures it ranked by', () => {
    const ranked = text({ ...none, ibu: 0, og: 1.05, color: 7 }, 71)
    expect(ranked).toContain('(ABV: —, IBU: 0, OG: 1.050, FG: —, EBC: 7)')
    expect(ranked).toContain('71%')
  })
})
