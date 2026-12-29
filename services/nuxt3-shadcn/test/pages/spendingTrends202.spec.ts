/** The trends on the Spending page (#202). Made-up shops, things and amounts. */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { SpendingSummary } from '@/composables/useSpending'
import SpendingPage from '@/pages/inventory/spending.vue'

const slot = { template: '<div><slot /></div>' }
const STUBS = {
  Icon: true,
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Card: slot, CardHeader: slot, CardTitle: slot, CardContent: slot,
  Badge: { template: '<span><slot /></span>' },
  Button: { template: '<button><slot /></button>' },
}

const money = (gross: number, orders = 1) => ({ gross, ex_vat: gross / 1.25, vat: gross - gross / 1.25, orders, lines: orders })
const group = (key: string, label: string, gross: number) => ({ key, label, ...money(gross) })
const shop = (id: number, label: string, gross: number) => ({ key: String(id), label, supplier_id: id, country: 'SK', ...money(gross) })

const things = (count: number) => Array.from({ length: count }, (_, i) => ({
  key: `name:${i}`, name: `Test thing ${i}`, category: 'misc', product_id: i ? null : 12, supplier: 'Test Malt Shop',
  per: i ? { quantity: 100, unit: 'g' } : { quantity: 1, unit: 'pcs' },
  orders: [
    { ordered_at: '2022-03-01T12:00:00+00:00', order_reference: 'T-1', supplier_id: 7, gross: 40, ex_vat: 32 },
    { ordered_at: '2024-03-01T12:00:00+00:00', order_reference: 'T-2', supplier_id: 7, gross: 46, ex_vat: 36.8 },
  ],
}))

const summary = (over: Partial<SpendingSummary> = {}): SpendingSummary => ({
  currency: 'EUR',
  all_time: money(500, 3), pending: money(0, 0), uncosted_lines: 0,
  first_ordered_at: '2022-03-01T12:00:00+00:00', last_ordered_at: '2024-03-01T12:00:00+00:00',
  by_year: [
    {
      key: '2022', label: '2022', ...money(400),
      by_group: [group('equipment', 'Equipment', 300), group('ingredients', 'Ingredients', 100)],
      by_supplier: [shop(7, 'Test Malt Shop', 400)], by_country: [group('SK', 'SK', 400)],
    },
    {
      key: '2024', label: '2024', ...money(100, 2),
      by_group: [group('ingredients', 'Ingredients', 120), group('discounts', 'Discounts and refunds', -20)],
      by_supplier: [shop(9, 'Test Other Shop', 100)], by_country: [group('SK', 'SK', 100)],
    },
  ],
  by_group: [group('equipment', 'Equipment', 300), group('ingredients', 'Ingredients', 220), group('discounts', 'Discounts and refunds', -20)],
  by_supplier: [shop(7, 'Test Malt Shop', 400), shop(9, 'Test Other Shop', 100)],
  by_country: [group('SK', 'SK', 500)],
  by_category: [],
  brewed: {
    by_year: [{ year: 2022, litres: 100, batches: 4 }, { year: 2024, litres: 25, batches: 1 }],
    before_first_order: { litres: 40, batches: 2 },
  },
  bought_again: things(2),
  ...over,
})

let page: VueWrapper
const plain = (text: string) => text.replace(/\u00A0/g, ' ')
const at = (name: string) => page.get(`[data-test="${name}"]`)
const has = (name: string) => page.find(`[data-test="${name}"]`).exists()
const button = (text: string) => page.findAll('button').find((b) => b.text() === text)!

async function open(over: Partial<SpendingSummary> = {}) {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(summary(over)), {
    headers: { 'content-type': 'application/json' },
  })))
  page = mount(SpendingPage, { global: { stubs: STUBS } })
  await flushPromises()
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2025-06-01T12:00:00Z') })
  vi.stubGlobal('definePageMeta', () => {})
})
afterEach(() => {
  page?.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('spending per year', () => {
  it('has a column for every year, also one without orders', async () => {
    await open()
    const years = page.findAll('[data-test^="year-"]')
    expect(years.map((y) => plain(y.text()))).toEqual(['€4002022', '€02023', '€1002024', '€02025'])
    expect(years.map((y) => y.attributes('disabled') !== undefined)).toEqual([false, true, false, true])
    expect(years[1].attributes('aria-label')).toBe('2023: no orders')
    expect(plain(years[0].attributes('aria-label')!)).toBe(
      '2022: €400.00. Equipment €300.00, ingredients €100.00, everything else €0.00.'
    )
  })

  it('hangs money that came back under the line', async () => {
    await open()
    const [in2022, in2024] = [at('year-2022'), at('year-2024')]
    expect(in2022.findAll('[data-test^="under-"]')).toHaveLength(0)
    expect(in2024.find('[data-test="bar-rest"]').exists()).toBe(false)
    const height = (el: { attributes: (name: string) => string | undefined }) => parseFloat(el.attributes('style')!.split('height:')[1])
    // 120 of ingredients up and 20 back down, on the scale of 400 up.
    expect(height(in2024.get('[data-test="bar-ingredients"]')) / height(in2024.get('[data-test="under-rest"]'))).toBeCloseTo(6)
    expect(height(in2022.get('[data-test="bar-equipment"]')) / height(in2022.get('[data-test="bar-ingredients"]'))).toBeCloseTo(3)
  })

  it('shows one year in the lists, and all of them again', async () => {
    await open()
    expect(plain(at('listed').text())).toBe('All years: €500.00')
    expect(has('supplier-7') && has('supplier-9')).toBe(true)

    await at('year-2024').trigger('click')
    expect(at('year-2024').attributes('aria-pressed')).toBe('true')
    expect(plain(at('listed').text())).toBe('Only 2024: €100.00')
    expect(has('supplier-7')).toBe(false)
    expect(plain(at('row-ingredients').text())).toContain('€120.00')
    // What is about all years stays about all years.
    expect(plain(at('all-time').text())).toBe('€500.00')

    await button('Show all years').trigger('click')
    expect(plain(at('listed').text())).toBe('All years: €500.00')

    await at('year-2022').trigger('click')
    await at('year-2022').trigger('click')
    expect(at('year-2022').attributes('aria-pressed')).toBe('false')
  })
})

describe('what a litre has cost', () => {
  it('goes down as more is brewed, and says what is counted', async () => {
    await open()
    expect(plain(at('litre').text())).toBe('€4.00')
    expect(page.text()).toContain('125 L brewed')
    expect([2022, 2023, 2024, 2025].map((y) => plain(at(`litre-${y}`).text()))).toEqual(['€4.00', '€4.00', '€4.00', '€4.00'])
    expect(at('brewed-2023').text()).toBe('0 L')
    expect(at('litres').text()).toContain('Water, gas and electricity are not in it.')
    expect(at('before').text()).toBe('40 L brewed before your first order here are not counted.')
  })

  it('can count the ingredients only, and without VAT', async () => {
    await open()
    await button('Ingredients only').trigger('click')
    expect(plain(at('litre-2022').text())).toBe('€1.00')
    expect(plain(at('litre-2025').text())).toBe('€1.76')
    await button('Excl. VAT').trigger('click')
    expect(plain(at('litre-2022').text())).toBe('€0.80')
    expect(plain(at('litre').text())).toBe('€3.20')
  })

  it('has a price under its dot where the line comes steeply down to it', async () => {
    await open({ brewed: { by_year: [{ year: 2022, litres: 20, batches: 1 }, { year: 2023, litres: 80, batches: 2 }], before_first_order: { litres: 0, batches: 0 } } })
    expect([2022, 2023, 2024].map((y) => at(`litre-${y}`).classes().includes('-translate-y-full'))).toEqual([true, false, true])
  })

  it('waits for the first brew', async () => {
    await open({ brewed: { by_year: [], before_first_order: { litres: 0, batches: 0 } } })
    expect(at('litre').text()).toBe('–')
    expect(page.text()).toContain('Nothing brewed yet')
    expect(at('litres').text()).toContain('Once you have brewed a batch')
  })
})

describe('the prices of what is bought again', () => {
  it('say what a thing cost first and last, and list the orders', async () => {
    await open()
    const first = at('price-name:0')
    expect(plain(first.text())).toContain('2 orders, 2022 to 2024')
    expect(plain(first.text())).toContain('€40.00 → €46.00')
    expect(first.get('[data-test="change"]').text()).toBe('+15 %')
    expect(first.text()).not.toContain('per ')
    expect(at('price-name:1').text()).toContain('per 100 g')
    expect(has('orders')).toBe(false)

    await first.get('button').trigger('click')
    expect(first.get('button').attributes('aria-expanded')).toBe('true')
    const links = first.findAll('a').map((a) => a.attributes('href'))
    expect(links).toEqual(['/inventory/orders/T-1?supplier=7', '/inventory/orders/T-2?supplier=7', '/products/12'])

    await first.get('button').trigger('click')
    expect(has('orders')).toBe(false)
  })

  it('shows the first eight, and all when asked', async () => {
    await open({ bought_again: things(11) })
    expect(page.findAll('[data-test^="price-"]')).toHaveLength(8)
    await button('Show all 11').trigger('click')
    expect(page.findAll('[data-test^="price-"]')).toHaveLength(11)
    await button('Show less').trigger('click')
    expect(page.findAll('[data-test^="price-"]')).toHaveLength(8)
  })

  it('says when there is nothing to compare yet', async () => {
    await open({ bought_again: [] })
    expect(at('prices').text()).toContain('When the same thing is on two orders')
  })
})
