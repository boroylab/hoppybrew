import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import StyleComparisonCard from '@/components/batch/StyleComparisonCard.vue'
import type { RecipeStats } from '@/composables/useBatchStylePicker'

const styleGuide = {
  abv: { min: 5.5, max: 7.5 },
  ibu: { min: 40, max: 70 },
  og: { min: 1.056, max: 1.07 },
  fg: { min: 1.008, max: 1.014 },
  color: { min: 6, max: 14 },
}

const recipeStats = { abv: 6.2, ibu: 55, og: 1.064, fg: 1.012, color: 12 }

describe('BatchStyleComparisonCard (StyleComparisonCard.vue)', () => {
  const factory = () =>
    mount(StyleComparisonCard, {
      props: { recipeStats, styleGuide, styleName: 'American IPA' },
    })

  it('renders the style name and recipe vitals', () => {
    const text = factory().text()
    expect(text).toContain('American IPA')
    expect(text).toContain('6.2%') // ABV value
    expect(text).toContain('55') // IBU value
    expect(text).toContain('1.064') // OG value
  })

  it('renders the style range min/max labels', () => {
    const text = factory().text()
    expect(text).toContain('5.5%') // abv min
    expect(text).toContain('7.5%') // abv max
    expect(text).toContain('40') // ibu min
    expect(text).toContain('70') // ibu max
  })

  it('emits openSelector when the style chip is clicked', async () => {
    const wrapper = factory()
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('openSelector')).toBeTruthy()
  })

  const place = (wrapper: ReturnType<typeof factory>, id: string, side: 'left' | 'width') =>
    parseFloat((wrapper.find(`[data-testid="${id}"]`).element as HTMLElement).style[side].replace('calc(', ''))

  it.each([
    ['abv', { abv: 5.5 }, { abv: { min: 5, max: 6 } }],
    ['ibu', { ibu: 30 }, { ibu: { min: 25, max: 40 } }],
    ['og', { og: 1.046 }, { og: { min: 1.044, max: 1.052 } }],
    // Beyond the usual end of the bar.
    ['og', { og: 1.115 }, { og: { min: 1.08, max: 1.12 } }],
    ['ibu', { ibu: 110 }, { ibu: { min: 60, max: 120 } }],
    ['og', { og: 1.02 }, { og: { min: 1.015, max: 1.03 } }],
  ])('has the %s marker inside the band when the figure is in style (#251)', (figure, stats, guide) => {
    const wrapper = mount(StyleComparisonCard, {
      props: {
        recipeStats: { ...recipeStats, ...stats }, styleGuide: { ...styleGuide, ...guide }, styleName: 'Any',
      },
    })
    const left = place(wrapper, `style-band-${figure}`, 'left')
    const marker = place(wrapper, `style-marker-${figure}`, 'left')
    expect(marker).toBeGreaterThan(left)
    expect(marker).toBeLessThan(left + place(wrapper, `style-band-${figure}`, 'width'))
  })

  it('writes the OG with its three decimals', () => {
    const wrapper = mount(StyleComparisonCard, {
      props: { recipeStats: { ...recipeStats, og: 1.05 }, styleGuide, styleName: 'Any' },
    })
    expect(wrapper.get('[data-testid="style-value-og"]').text()).toBe('1.050')
  })

  it('has the marker outside the band when the figure is out of style', () => {
    const wrapper = mount(StyleComparisonCard, {
      props: { recipeStats: { ...recipeStats, og: 1.13 }, styleGuide: { ...styleGuide, og: { min: 1.08, max: 1.12 } }, styleName: 'Any' },
    })
    expect(place(wrapper, 'style-marker-og', 'left')).toBeGreaterThan(
      place(wrapper, 'style-band-og', 'left') + place(wrapper, 'style-band-og', 'width')
    )
  })

  it.each([
    // "8 % and up", and "up to 12 IBU".
    ['abv', { abv: 9 }, { abv: { min: 8, max: null } }, true, '8.0%'],
    ['abv', { abv: 5 }, { abv: { min: 8, max: null } }, false, '8.0%'],
    ['ibu', { ibu: 8 }, { ibu: { min: null, max: 12 } }, true, '12'],
    ['ibu', { ibu: 30 }, { ibu: { min: null, max: 12 } }, false, '12'],
  ])('compares the %s with a style that gives one limit only', (figure, stats, guide, inside, label) => {
    const wrapper = mount(StyleComparisonCard, {
      props: { recipeStats: { ...recipeStats, ...stats }, styleGuide: { ...styleGuide, ...guide }, styleName: 'Any' },
    })
    const left = place(wrapper, `style-band-${figure}`, 'left')
    const right = left + place(wrapper, `style-band-${figure}`, 'width')
    const marker = place(wrapper, `style-marker-${figure}`, 'left')
    expect(marker > left && marker < right).toBe(inside)
    expect(wrapper.text()).toContain(label)
  })

  it('has the colour marker on the beer\'s own colour', () => {
    // 39.4 EBC is 20 SRM, the middle of the 1 to 40 SRM scale it lies on.
    const wrapper = mount(StyleComparisonCard, {
      props: { recipeStats: { ...recipeStats, color: 39.4 }, styleGuide, styleName: 'Any' },
    })
    expect(place(wrapper, 'style-marker-colour', 'left')).toBeCloseTo(48.7, 0)
  })

  it('shows a dash and no mark for a figure the recipe does not have (#229)', () => {
    const none = { abv: null, ibu: null, og: null, fg: null, color: null }
    const marks = (stats: Partial<RecipeStats>) =>
      mount(StyleComparisonCard, {
        props: { recipeStats: { ...none, ...stats }, styleGuide, styleName: 'American IPA' },
      })
    const wrapper = marks({})
    expect(wrapper.findAll('.w-14').map((figure) => figure.text())).toEqual(['—', '—', '—', '—'])
    expect(wrapper.findAll('.shadow-md')).toHaveLength(0)
    expect(wrapper.html()).not.toContain('NaN')
    // The style itself is still there to read, and a 0 is a figure.
    expect(wrapper.text()).toContain('5.5%')
    const unhopped = marks({ ibu: 0 })
    expect(unhopped.findAll('.w-14').map((figure) => figure.text())).toEqual(['—', '0', '—', '—'])
    expect(unhopped.findAll('.shadow-md')).toHaveLength(1)
  })

  it('draws no range for a style that states none', () => {
    const wrapper = mount(StyleComparisonCard, {
      props: {
        recipeStats,
        styleGuide: { abv: null, ibu: { min: 0, max: 10 }, og: null },
        styleName: 'Select Style',
      },
    })
    expect(wrapper.text()).not.toContain('5.5%')
    expect(wrapper.html()).not.toContain('NaN')
    expect(wrapper.find('.bg-hop\\/60').attributes('style')).toContain('left: 0%')
    expect(wrapper.find('.bg-yeast\\/60').exists()).toBe(false)
  })
})
