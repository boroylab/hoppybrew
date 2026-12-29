/** Spending per year, per litre and per thing bought again (#202). Made-up amounts. */
import { describe, expect, it } from 'vitest'
import type { BoughtAgain, SpendingSummary, SpendingYear } from '@/composables/useSpending'
import { litreCosts, priceRows, yearColumns } from '@/lib/spendingTrends'

const money = (gross: number) => ({ gross, ex_vat: gross / 1.25, vat: gross - gross / 1.25, orders: 1, lines: 1 })
const year = (key: string, groups: Record<string, number>): SpendingYear => ({
  key,
  label: key,
  ...money(Object.values(groups).reduce((a, b) => a + b, 0)),
  by_group: Object.entries(groups).map(([group, gross]) => ({ key: group, label: group, ...money(gross) })),
  by_supplier: [],
  by_country: [],
})
const summary = (years: SpendingYear[], litres: Record<number, number> = {}) =>
  ({
    by_year: years,
    brewed: {
      by_year: Object.entries(litres).map(([y, l]) => ({ year: Number(y), litres: l, batches: 1 })),
      before_first_order: { litres: 0, batches: 0 },
    },
  }) as unknown as SpendingSummary

describe('the columns per year', () => {
  it('split a year in equipment, ingredients and the rest', () => {
    const [column] = yearColumns(
      summary([year('2024', { equipment: 100, ingredients: 40, packaging: 10, shipping_fees: 5, discounts: -3 })]),
      'gross', 2024
    )
    expect(column).toEqual({ year: 2024, orders: 1, total: 152, equipment: 100, ingredients: 40, rest: 12 })
  })

  it('follow the choice of VAT', () => {
    const [column] = yearColumns(summary([year('2024', { equipment: 100, ingredients: 50 })]), 'ex_vat', 2024)
    expect(column).toMatchObject({ total: 120, equipment: 80, ingredients: 40, rest: 0 })
  })

  it('have an empty one for a year without orders, up to this year', () => {
    const columns = yearColumns(summary([year('2022', { equipment: 1 }), year('2024', { equipment: 2 })]), 'gross', 2026)
    expect(columns.map((c) => [c.year, c.orders, c.total])).toEqual([
      [2022, 1, 1], [2023, 0, 0], [2024, 1, 2], [2025, 0, 0], [2026, 0, 0],
    ])
  })

  it('do not make hundreds of years of a date typed wrong', () => {
    const columns = yearColumns(summary([year('202', { equipment: 1 }), year('2024', { equipment: 2 })]), 'gross', 2024)
    expect(columns.map((c) => c.year)).toEqual([202, 2024])
  })

  it('are none without orders', () => {
    expect(yearColumns(summary([]), 'gross', 2026)).toEqual([])
  })
})

describe('what a litre has cost so far', () => {
  const bought = summary(
    [year('2022', { equipment: 300, ingredients: 100 }), year('2024', { ingredients: 100 })],
    { 2022: 100, 2023: 100, 2024: 50 }
  )

  it('shares everything bought up to then over every litre brewed up to then', () => {
    expect(litreCosts(bought, 'gross', 'everything', 2024)).toEqual([
      { year: 2022, litres: 100, cost: 4 },
      { year: 2023, litres: 100, cost: 2 },
      { year: 2024, litres: 50, cost: 2 },
    ])
  })

  it('can count the ingredients only, and without VAT', () => {
    expect(litreCosts(bought, 'gross', 'ingredients', 2024).map((p) => p.cost)).toEqual([1, 0.5, 0.8])
    expect(litreCosts(bought, 'ex_vat', 'ingredients', 2024).map((p) => p.cost)).toEqual([0.8, 0.4, 0.64])
  })

  it('has no price before the first brew, and counts what was bought then', () => {
    const late = summary([year('2022', { equipment: 90 }), year('2023', { ingredients: 10 })], { 2023: 50 })
    expect(litreCosts(late, 'gross', 'everything', 2023).map((p) => p.cost)).toEqual([null, 2])
  })
})

describe('the prices of what is bought again', () => {
  const thing = (key: string, ...orders: [string, number][]): BoughtAgain => ({
    key, name: key, category: 'misc', product_id: null, supplier: null, per: { quantity: 1, unit: 'pcs' },
    orders: orders.map(([day, gross]) => ({
      ordered_at: `${day}T12:00:00+00:00`, order_reference: null, supplier_id: null, gross, ex_vat: gross / 1.25,
    })),
  })

  it('say the first and last price and the change', () => {
    const rows = priceRows([
      thing('up', ['2022-01-01', 40], ['2024-01-01', 46]),
      thing('down', ['2022-01-01', 40], ['2024-01-01', 30]),
      thing('same', ['2022-01-01', 40], ['2023-01-01', 50], ['2024-01-01', 40]),
    ], 'gross')
    expect(rows.map((r) => [r.from, r.to, r.change])).toEqual([[40, 46, 15], [40, 30, -25], [40, 40, 0]])
  })

  it('are drawn on one scale of time and change', () => {
    const [cheap, dear] = priceRows([
      thing('cheap', ['2022-01-01', 1], ['2024-01-01', 2]),
      thing('dear', ['2023-01-01', 100], ['2024-01-01', 150]),
    ], 'gross')
    expect(cheap.dots.map((d) => [d.x, d.y])).toEqual([[0, 0], [1, 1]])
    expect(dear.dots[0].x).toBeCloseTo(0.5, 2)
    expect(dear.dots.map((d) => d.y)).toEqual([0, 0.5])
  })

  it('that never changed lie in the middle', () => {
    const [row] = priceRows([thing('same', ['2022-01-01', 3], ['2024-01-01', 3])], 'gross')
    expect(row.dots.map((d) => d.y)).toEqual([0.5, 0.5])
    expect(priceRows([], 'gross')).toEqual([])
  })
})
