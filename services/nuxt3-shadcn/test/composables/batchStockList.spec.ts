/**
 * The list of what a batch takes from stock: the amount each line proposes,
 * the stock items it can be taken from, and what is sent for the ticked ones.
 */
import { describe, expect, it } from 'vitest'
import {
  chooseItem,
  choicesFor,
  linesToTake,
  pickRows,
  proposedAmount,
  drawnFrom,
  shortItems,
  shownQuantity,
  typedQuantity,
  type StockChoice,
} from '@/composables/batchStockList'
import type { BatchStockLine } from '@/composables/inventoryLedger/types'

const line = (over: Partial<BatchStockLine> = {}): BatchStockLine => ({
  inventory_item_type: 'fermentable',
  inventory_item_id: 31,
  name: 'Pale Malt',
  amount: 5,
  unit: 'kg',
  on_hand: 6,
  stock_item: { id: 1, name: 'Pale Malt', unit: 'kg', on_hand: 6 },
  matched_by: 'name',
  status: 'open',
  taken: null,
  ...over,
})
const item = (id: number, name: string, over: Partial<StockChoice> = {}): StockChoice => ({
  id, name, category: 'fermentable', unit: 'kg', onHand: 6, ...over,
})

describe('amounts', () => {
  it('shows no binary leftovers', () => {
    expect(shownQuantity(0.1 + 0.2)).toBe('0.3')
    expect(shownQuantity(20)).toBe('20')
  })

  it.each([['4.5', 4.5], ['4,5', 4.5], [' 3 ', 3], ['', null], ['0', null], ['-1', null], ['abc', null]])(
    'reads "%s" as %s', (text, amount) => expect(typedQuantity(text)).toBe(amount)
  )

  it.each([
    // The batch's own amount, whatever weight the stock is counted in.
    [{ amount: 4.5, unit: 'kg' }, 'g', { amount: '4.5', unit: 'kg' }],
    [{ amount: 1, unit: 'pkg' }, 'pkg', { amount: '1', unit: 'pkg' }],
    // 5 grams are not 5 packs: left for the person to say.
    [{ amount: 5, unit: 'g' }, 'pkg', { amount: '', unit: 'pkg' }],
    [{ amount: null, unit: 'g' }, 'g', { amount: '', unit: 'g' }],
    // A yeast that does not say its unit is not guessed; a misc is what its
    // stock is counted in.
    [{ amount: 0.01, unit: null, inventory_item_type: 'yeast' as const }, 'pkg', { amount: '', unit: 'pkg' }],
    [{ amount: 5, unit: null, inventory_item_type: 'misc' as const }, 'kg', { amount: '5', unit: 'g' }],
  ])('proposes for %o counted in %s', (over, stockUnit, proposed) => {
    expect(proposedAmount(line(over), stockUnit)).toEqual(proposed)
  })
})

describe('the rows', () => {
  it('ticks what was found, and leaves out what was taken', () => {
    const rows = pickRows([
      line(),
      line({ inventory_item_id: 32, name: 'Oats', stock_item: null, matched_by: null }),
      line({ inventory_item_id: 33, status: 'taken' }),
      line({ inventory_item_id: 34, status: 'imported' }),
      line({ inventory_item_id: 35, unit: 'g', stock_item: { id: 9, name: 'Tablets', unit: 'pkg', on_hand: 2 } }),
    ])
    expect(rows.map((r) => [r.key, r.take, r.amount, r.itemId, r.editing])).toEqual([
      ['fermentable:31', true, '5', 1, false],
      ['fermentable:32', false, '', null, false],
      // Found, but the amount has to be typed: its box is open.
      ['fermentable:35', false, '', 9, true],
    ])
  })

  it('takes nothing again that was recorded by hand (#408)', () => {
    const by_hand = (quantity: number, unit = 'g') => ({ amount: 50, unit: 'g', by_hand: { quantity, unit } })
    const row = (over: Partial<BatchStockLine>) => {
      const [found] = pickRows([line({ stock_item: { id: 1, name: 'Fuggle', unit: 'g', on_hand: 50 }, ...over })])
      return [found.take, found.amount]
    }
    expect(row(by_hand(50))).toEqual([false, '50'])
    // 20 of the 50 g: the rest.
    expect(row(by_hand(20))).toEqual([true, '30'])
    expect(row(by_hand(0.02, 'kg'))).toEqual([true, '30'])
    // Nobody can compare a pack with 50 g.
    expect(row(by_hand(1, 'pkg'))).toEqual([false, '50'])
  })

  it('offers the kind\'s items, the likeliest name first, and the match even when retired', () => {
    const stock = [
      item(2, 'Oats'),
      item(3, 'Maltings Pale 5 kg'),
      item(4, 'Fuggle', { category: 'hop', unit: 'g' }),
    ]
    expect(choicesFor(line(), stock).map((c) => c.id)).toEqual([1, 3, 2])
  })

  it('picking an item ticks the row with the batch\'s amount; "Not from stock" unticks it', () => {
    const [row] = pickRows([line({ stock_item: null })])
    chooseItem(row, item(3, 'Maltings Pale 5 kg', { unit: 'g' }))
    expect(row).toMatchObject({ take: true, itemId: 3, amount: '5', unit: 'kg' })
    chooseItem(row, null)
    expect(row).toMatchObject({ take: false, itemId: null, amount: '' })
  })
})

describe('what is sent', () => {
  it('the ticked rows, from the item each names, in the typed amount', () => {
    const rows = pickRows([line(), line({ inventory_item_id: 32 }), line({ inventory_item_id: 33 })])
    rows[0].amount = '4,2'
    rows[1].take = false
    rows[2].amount = ''
    expect(linesToTake(rows, () => 'kg')).toEqual([
      { inventory_item_type: 'fermentable', inventory_item_id: 31, quantity_used: 4.2, unit: 'kg', stock_item_id: 1 },
    ])
  })

  it('finds the items two rows together take too much of', () => {
    const rows = pickRows([line({ amount: 4 }), line({ inventory_item_id: 32, amount: 4 })])
    expect([...shortItems(rows, [item(1, 'Pale Malt')])]).toEqual([1])
    rows[1].take = false
    expect([...shortItems(rows, [item(1, 'Pale Malt')])]).toEqual([])
  })

  describe('two stock items of one ingredient (#342)', () => {
    const HOPS = [
      item(1, 'Fuggle', { category: 'hop', unit: 'g', onHand: 70 }),
      item(2, 'Fuggle old bag', { category: 'hop', unit: 'kg', onHand: 0.06 }),
      item(3, 'Saaz', { category: 'hop', unit: 'g', onHand: 10 }),
    ]
    const hop = (id: number, amount: number) => line({
      inventory_item_type: 'hop', inventory_item_id: id, name: 'Fuggle', amount, unit: 'g',
      stock_item: { id: 1, name: 'Fuggle', unit: 'g', on_hand: 70 },
      also: [{ id: 2, name: 'Fuggle old bag', unit: 'kg', on_hand: 0.06, each: 1000 }],
    })
    const seen = (rows: ReturnType<typeof pickRows>) =>
      rows.map((row) => drawnFrom(rows, HOPS).get(row.key)).map((d) => [d?.from.map((i) => i.id), d?.onHand, d?.short])

    it('100 g come from 70 g and 0.06 kg, and nothing is short', () => {
      const rows = pickRows([hop(1, 100)])
      expect(seen(rows)).toEqual([[[1, 2], 130, false]])
      expect(shortItems(rows, HOPS).size).toBe(0)
    })

    it('two additions share both; 140 g is too much of 130 g', () => {
      const rows = pickRows([hop(1, 60), hop(2, 40)])
      expect(seen(rows)).toEqual([[[1], 130, false], [[1, 2], 130, false]])
      rows[1].amount = '80'
      expect([...shortItems(rows, HOPS)]).toEqual([1, 2])
    })

    it('the item picked is first, in its own unit; another one is alone', () => {
      const rows = pickRows([hop(1, 100)])
      chooseItem(rows[0], HOPS[1])
      expect(seen(rows)[0][0]).toEqual([2, 1])
      expect(seen(rows)[0][1]).toBeCloseTo(0.13)
      expect(seen(rows)[0][2]).toBe(false)
      chooseItem(rows[0], HOPS[2])
      expect(seen(rows)).toEqual([[[3], 10, true]])
    })
  })
})
