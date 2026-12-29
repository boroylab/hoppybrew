/**
 * The product view's components (#66), split out of
 * pages/products/[id]/index.vue: inventory, information with the alias
 * editor, supplier, price history and the Add to Shopping List dialog. What each shows from its props, and
 * which events it sends.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ProductAddToListDialog from '@/components/products/detail/ProductAddToListDialog.vue'
import ProductInfoCard from '@/components/products/detail/ProductInfoCard.vue'
import ProductInventoryCard from '@/components/products/detail/ProductInventoryCard.vue'
import ProductPriceHistoryCard from '@/components/products/detail/ProductPriceHistoryCard.vue'
import ProductSupplierCard from '@/components/products/detail/ProductSupplierCard.vue'
import { formatProductDate } from '@/composables/productDetail'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Dialog: slot,
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
}
const PRODUCT = {
  id: 1, supplier_id: 1, name: 'Pilsner Malt', manufacturer: 'Weyermann', category: 'malt', price: 38.9,
  currency: 'EUR', package_size: '25 kg', package_unit: 'kg', package_size_value: 25, price_per_unit: 1.556,
  in_stock: true, stock_quantity: 0, ebc_color: '3-4.5', external_product_id: 'MAR-1', match_status: 'matched',
  product_url: 'https://shop.example.com/p/pils', first_seen_at: '2026-10-02T09:30:00Z', created_at: '2026-10-02T09:30:00Z',
} as any
const buttonWith = (wrapper: any, text: string) =>
  wrapper.findAll('button').find((b: any) => b.text().trim() === text)

describe('ProductInventoryCard', () => {
  const mountCard = (props: Record<string, unknown>) =>
    mount(ProductInventoryCard, { props: { items: [], loading: false, error: null, summary: null, ...props } as any, global: { stubs } })

  it('shows loading, an error, or nothing linked yet', () => {
    expect(mountCard({ loading: true }).text()).toContain('Loading inventory...')
    expect(mountCard({ error: 'Failed to load inventory' }).text()).toContain('Failed to load inventory')
    expect(mountCard({}).text()).toContain('Nothing in your inventory goes by this name.')
  })

  it('lists the linked items with the total and the nearest expiry', () => {
    const wrapper = mountCard({
      items: [{ id: 4, name: 'Sack A', category: 'fermentable', current_stock: 25000, current_stock_unit: 'g', nearest_expiry: '2027-03-15' }],
      summary: { totals: [{ quantity: 25000, unit: 'g' }], nearestExpiry: '2027-03-15' },
    })
    expect(wrapper.text()).toMatch(/On hand\s*25,000 g/)
    expect(wrapper.text()).toMatch(/Nearest expiry\s*15 Mar 2027/)
    expect(wrapper.get('a').attributes('href')).toBe('/inventory/items/4')
  })
})

describe('ProductInfoCard', () => {
  it('shows the specs and edits the aliases', async () => {
    const wrapper = mount(ProductInfoCard, {
      props: { product: PRODUCT, aliases: ['Pils', 'Pilsen Malt'], savingAliases: true, newAlias: '' },
      global: { stubs },
    })
    const text = wrapper.text()
    expect(text).toContain('25 kg')
    expect(text).toContain('€1.56/kg')
    expect(text).toContain('3-4.5')
    expect(text).toContain('Stock Quantity')
    expect(text).toContain('MAR-1')
    expect(text).toContain('Saving…')
    await wrapper.findAll('button[aria-label="Remove alias"]')[1].trigger('click')
    expect(wrapper.emitted('remove-alias')).toEqual([['Pilsen Malt']])
    const input = wrapper.get('input')
    await input.setValue('Bohemian')
    expect(wrapper.emitted('update:newAlias')).toEqual([['Bohemian']])
    await input.trigger('keydown', { key: 'Enter' })
    await input.trigger('blur')
    expect(wrapper.emitted('add-alias')).toHaveLength(2)
  })
})

describe('ProductSupplierCard', () => {
  it('shows the supplier, or Unknown and N/A without one', () => {
    const wrapper = mount(ProductSupplierCard, {
      props: { product: PRODUCT, supplier: { id: 1, name: 'Example Homebrew Shop', country_code: 'SK', currency: 'EUR', website_url: 'https://shop.example.com', is_active: true } as any },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('🇸🇰')
    expect(wrapper.text()).toContain('Example Homebrew Shop')
    expect(wrapper.findAll('a').map((a) => a.attributes('href'))).toEqual(['https://shop.example.com', 'https://shop.example.com/p/pils'])
    const none = mount(ProductSupplierCard, { props: { product: { ...PRODUCT, product_url: '' }, supplier: undefined }, global: { stubs } })
    expect(none.text()).toContain('Unknown')
    expect(none.findAll('a')).toHaveLength(0)
    expect(none.text()).toContain('Price last read')
  })

  it('links only to web pages', () => {
    const wrapper = mount(ProductSupplierCard, {
      props: { product: { ...PRODUCT, product_url: 'data:text/plain,x' }, supplier: { id: 1, name: 'Shop', country_code: 'SK', currency: 'EUR', website_url: 'shop.example.com', is_active: true } as any },
      global: { stubs },
    })
    expect(wrapper.findAll('a').map((a) => a.attributes('href'))).toEqual(['https://shop.example.com'])
  })
})

describe('ProductPriceHistoryCard', () => {
  it('lists each price with the change from the one before', () => {
    const wrapper = mount(ProductPriceHistoryCard, {
      props: { priceHistory: [
        { price: 38.9, currency: 'EUR', recorded_at: '2026-11-29T09:30:00Z' },
        { price: 36.5, currency: 'EUR', recorded_at: '2026-11-11T09:30:00Z' },
      ] },
      global: { stubs },
    })
    expect(wrapper.text()).toMatch(/\+€\s?2\.40/)
    expect(wrapper.text()).toMatch(/€\s?38\.90/)
    expect(wrapper.text()).toContain(formatProductDate('2026-11-29T09:30:00Z'))
    expect(mount(ProductPriceHistoryCard, { props: { priceHistory: [] }, global: { stubs } }).text()).toContain('Only one price has been read so far. Changes are kept here.')
  })

  it('shows no change between two currencies', () => {
    const text = mount(ProductPriceHistoryCard, {
      props: { priceHistory: [
        { price: 34, currency: 'EUR', recorded_at: '2026-11-29T09:30:00Z' },
        { price: 849, currency: 'CZK', recorded_at: '2026-11-11T09:30:00Z' },
      ] },
      global: { stubs },
    }).text()
    expect(text).toContain('849')
    expect(text).not.toContain('815')
  })
})

describe('ProductAddToListDialog', () => {
  it('edits quantity and reason by v-model and adds', async () => {
    const wrapper = mount(ProductAddToListDialog, {
      props: { open: true, quantity: 1, priority: 'normal', reason: '', productName: 'Pilsner Malt', adding: false },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('Add Pilsner Malt to your shopping list')
    await wrapper.get('input[role="spinbutton"]').setValue('3')
    expect(wrapper.emitted('update:quantity')).toEqual([[3]])
    await wrapper.get('textarea').setValue('Next pils')
    expect(wrapper.emitted('update:reason')).toEqual([['Next pils']])
    expect(wrapper.findAll('.option').map((o) => o.attributes('data-value'))).toEqual(['low', 'normal', 'high', 'urgent'])
    await buttonWith(wrapper, 'Add to List').trigger('click')
    expect(wrapper.emitted('add')).toHaveLength(1)
    await buttonWith(wrapper, 'Cancel').trigger('click')
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('asks which pack when the shops have several, and not for one', async () => {
    const dialog = (packs: { id: string; label: string }[]) => mount(ProductAddToListDialog, {
      props: { open: true, quantity: 1, priority: 'normal', reason: '', pack: '4', packs, adding: false },
      global: { stubs },
    })
    expect(dialog([{ id: '4', label: 'Shop A' }]).text()).not.toContain('Which one')
    const two = dialog([{ id: '4', label: 'Shop A · €4.90' }, { id: '4/250 g', label: 'Shop A · €5.20' }])
    expect(two.text()).toContain('Which one')
    expect(two.text()).toContain('Shop A · €5.20')
    expect(two.findAll('.option').slice(0, 2).map((o) => o.attributes('data-value'))).toEqual(['4', '4/250 g'])
  })

  it('is disabled while adding', () => {
    const wrapper = mount(ProductAddToListDialog, {
      props: { open: true, quantity: 1, priority: 'normal', reason: '', adding: true },
      global: { stubs },
    })
    expect(buttonWith(wrapper, 'Add to List').attributes('disabled')).toBeDefined()
  })
})
