/** The names of our own product categories and tags (#711), and the tag chips. */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ProductTagChips from '@/components/products/ProductTagChips.vue'
import { humanizeTaxonomyKey, indexTaxonomy, subcategoryLabel, tagLabel } from '@/composables/productTaxonomy'
import type { ProductTaxonomy } from '@/composables/useSupplierProducts'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const global = { stubs: { Icon, NuxtLink } }

const TAXONOMY: ProductTaxonomy = {
  version: 1,
  categories: [
    {
      key: 'kegging', label: 'Kegging', count: 120,
      subcategories: [
        { key: 'kegs', label: 'Kegs', count: 50 },
        { key: 'couplers', label: 'Couplers', count: 70 },
      ],
    },
    {
      key: 'fittings', label: 'Fittings', count: 40,
      subcategories: [{ key: 'tri-clamp', label: 'Tri-clamp', count: 40 }],
    },
  ],
  tags: [
    { key: 'ball-lock', label: 'Ball lock', count: 30 },
    { key: 'tc-1.5', label: 'TC 1.5"', count: 12 },
    { key: 'co2', label: 'CO2', count: 9 },
  ],
}

describe('the taxonomy helpers', () => {
  it('names a key from the tree, or from the key itself', () => {
    const index = indexTaxonomy(TAXONOMY)
    expect(subcategoryLabel(index, 'couplers')).toBe('Couplers')
    expect(subcategoryLabel(index, 'wort-chilling')).toBe('Wort chilling')
    expect(tagLabel(index, 'tc-1.5')).toBe('TC 1.5"')
    expect(humanizeTaxonomyKey('')).toBe('')
    expect(index.subcategory.get('kegs')?.parent).toBe('kegging')
  })
})

describe('ProductTagChips', () => {
  it('shows the commonest tags with counts, the chosen ones first', async () => {
    const chips = mount(ProductTagChips, {
      props: { tags: TAXONOMY.tags, selected: ['co2', 'stainless'], limit: 1 }, global,
    })
    const buttons = chips.findAll('button')
    expect(buttons.map((b) => [b.text(), b.attributes('aria-pressed')])).toEqual([
      ['CO2', 'true'], ['Stainless', 'true'], ['Ball lock 30', 'false'], ['+1 more', undefined],
      ['Clear tags', undefined],
    ])
    await buttons[2].trigger('click')
    await buttons[0].trigger('click')
    expect(chips.emitted('toggle')).toEqual([['ball-lock'], ['co2']])
    await buttons[3].trigger('click')
    expect(chips.text()).toContain('TC 1.5" 12')
  })

  it('shows nothing without tags', () => {
    expect(mount(ProductTagChips, { props: { tags: [], selected: [] }, global }).html()).toBe('<!--v-if-->')
  })
})
