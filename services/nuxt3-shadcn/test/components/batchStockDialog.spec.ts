/**
 * The list of what a batch takes out of stock, as the person sees it on Start
 * Brew Day and from the batch's menu.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, reactive } from 'vue'
import BatchStockDialog from '@/components/batch/BatchStockDialog.vue'
import { changeRows, pickRows, shortItems, type StockChoice } from '@/composables/batchStockList'
import type { BatchStockLine } from '@/composables/inventoryLedger/types'

const line = (id: number, name: string, over: Partial<BatchStockLine> = {}): BatchStockLine => ({
  inventory_item_type: 'fermentable',
  inventory_item_id: id,
  name,
  amount: 5,
  unit: 'kg',
  on_hand: 6,
  stock_item: { id: 1, name: 'Maltings Pale 5 kg', unit: 'kg', on_hand: 6 },
  matched_by: 'product',
  status: 'open',
  taken: null,
  ...over,
})
const STOCK: StockChoice[] = [
  { id: 1, name: 'Maltings Pale 5 kg', category: 'fermentable', unit: 'kg', onHand: 6 },
  { id: 2, name: 'Old sack of barley', category: 'fermentable', unit: 'kg', onHand: 2 },
]
const pass = { template: '<div><slot /></div>' }

function mountList(lines: BatchStockLine[], mode: 'start' | 'menu' = 'start', extra = {}) {
  const state = reactive({ rows: pickRows(lines), changes: changeRows(lines), events: [] as unknown[][] })
  const Page = defineComponent({
    setup: () => () =>
      h(BatchStockDialog, {
        open: true,
        mode,
        startLabel: 'Start Brew Day',
        rows: state.rows,
        changes: state.changes,
        stock: STOCK,
        done: lines.filter((l) => l.status !== 'open'),
        short: shortItems(state.rows, STOCK),
        onConfirm: () => state.events.push(['confirm']),
        onRetry: () => state.events.push(['retry']),
        onPutBack: (put: BatchStockLine[]) => state.events.push(['put-back', put.map((l) => l.inventory_item_id)]),
        onChangeTaken: (l: BatchStockLine) => state.events.push(['change-taken', l.inventory_item_id]),
        ...extra,
      }),
  })
  const wrapper = mount(Page, {
    global: {
      stubs: {
        Icon: true, Dialog: pass, DialogContent: pass, DialogHeader: pass,
        DialogTitle: pass, DialogDescription: pass, DialogFooter: pass,
      },
    },
  })
  const button = (label: string) => wrapper.findAll('button').find((b) => b.text() === label)
  return { wrapper, state, button }
}

describe('on Start Brew Day', () => {
  it('shows each ingredient ticked, with its stock item and the full amount', async () => {
    const { wrapper, state, button } = mountList([line(31, 'Pale Malt')])
    const row = wrapper.get('[data-testid="batch-stock-row"]')
    expect((row.get('input[type="checkbox"]').element as HTMLInputElement).checked).toBe(true)
    expect(row.text()).toContain('5 kg from Maltings Pale 5 kg')
    // Nothing to fill in until "Change".
    expect(wrapper.find('select').exists()).toBe(false)
    await button('Start Brew Day')!.trigger('click')
    expect(state.events).toEqual([['confirm']])
  })

  it('a line can be left out, and the brew day still started', async () => {
    const { wrapper, state, button } = mountList([line(31, 'Pale Malt')])
    await wrapper.get('input[type="checkbox"]').setValue(false)
    expect(state.rows[0].take).toBe(false)
    expect(button('Start Brew Day')!.attributes('disabled')).toBeUndefined()
  })

  it('"Change" opens the stock item and the amount', async () => {
    const { wrapper, state, button } = mountList([line(31, 'Pale Malt')])
    await button('Change')!.trigger('click')
    await wrapper.get('select').setValue('2')
    expect(state.rows[0]).toMatchObject({ itemId: 2, amount: '5', take: true })
    expect(wrapper.get('[data-testid="batch-stock-short"]').text()).toContain('Only 2 kg in stock')
    await wrapper.get('input[aria-label="Amount of Pale Malt in kg"]').setValue('1,5')
    expect(state.rows[0].amount).toBe('1,5')
    expect(wrapper.find('[data-testid="batch-stock-short"]').exists()).toBe(false)
  })

  it('an ingredient that was not found can be picked from the stock', async () => {
    const { wrapper, state, button } = mountList([line(32, 'Oats', { stock_item: null, matched_by: null })])
    expect(wrapper.text()).toContain('Not found in your stock')
    expect(wrapper.get('input[type="checkbox"]').attributes('disabled')).toBeDefined()
    await button('Choose')!.trigger('click')
    await wrapper.get('select').setValue('2')
    expect(state.rows[0]).toMatchObject({ itemId: 2, take: true, amount: '5' })
  })

  it('offers what the batch asks for beyond what was taken before (#379)', async () => {
    const taken = { quantity: 5, unit: 'kg', wanted: 10 }
    const { wrapper, state } = mountList([
      line(31, 'Pale Malt', { status: 'taken', amount: 10, on_hand: 3, taken }),
      line(33, 'Wheat', { status: 'taken', taken: { quantity: 2, unit: 'kg' } }),
    ])
    const list = wrapper.get('[data-testid="batch-stock-changes"]')
    expect(list.text()).toContain('Pale Malt: Take 5 kg more')
    expect(list.text()).toContain('5 of 10 kg taken')
    expect(list.text()).toContain('Only 3 kg in stock')
    expect(list.text()).not.toContain('Wheat')
    await list.get('input[type="checkbox"]').setValue(false)
    expect(state.changes[0].take).toBe(false)
  })

  it('says what was recorded by hand, and leaves it unticked (#408)', () => {
    const { wrapper } = mountList([line(31, 'Pale Malt', { by_hand: { quantity: 5, unit: 'kg' } })])
    expect(wrapper.get('[data-testid="batch-stock-by-hand"]').text()).toBe('5 kg already recorded by hand for this batch')
    expect((wrapper.get('input[type="checkbox"]').element as HTMLInputElement).checked).toBe(false)
  })

  it('names what there is no stock of at all in one line', () => {
    const { wrapper } = mountList([
      line(31, 'Pale Malt'),
      line(41, 'Fuggle', { inventory_item_type: 'hop', unit: 'g', stock_item: null, matched_by: null }),
    ])
    expect(wrapper.findAll('[data-testid="batch-stock-row"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="batch-stock-absent"]').text()).toBe('Not in your stock: Fuggle.')
  })
})

describe('from the batch menu', () => {
  const TAKEN = line(33, 'Wheat', { status: 'taken', taken: { quantity: 2, unit: 'kg', stock_item_name: 'Wheat 5 kg' } })
  const IMPORTED = line(34, 'Rye', { status: 'imported', taken: { quantity: 1, unit: 'kg', stock_item_name: 'Rye' } })

  it('shows what was taken, to put back, but not what an import took', async () => {
    const { wrapper, state, button } = mountList([TAKEN, IMPORTED], 'menu')
    const done = wrapper.get('[data-testid="batch-stock-done"]')
    expect(done.text()).toContain('2 kg from Wheat 5 kg')
    expect(done.text()).toContain('1 kg, taken by the Brewfather import')
    expect(done.findAll('button').map((b) => b.text())).toEqual(['Put back'])
    await button('Put back')!.trigger('click')
    expect(state.events).toEqual([['put-back', [33]]])
    // Nothing left to take: no button for it.
    expect(button('Take from stock')).toBeUndefined()
  })

  it.each([
    [7.2, '4.8 of 7.2 kg taken', 'Take 2.4 kg more'],
    [4, '4.8 kg taken, the batch needs 4 kg now', 'Put 0.8 kg back'],
  ])('offers the difference when the batch now asks for %s kg (#242)', async (wanted, text, label) => {
    const { wrapper, state, button } = mountList(
      [line(33, 'Wheat', { status: 'taken', amount: wanted, taken: { quantity: 4.8, unit: 'kg', wanted } })],
      'menu'
    )
    expect(wrapper.get('[data-testid="batch-stock-taken"]').text()).toContain(text)
    await button(label)!.trigger('click')
    expect(state.events).toEqual([['change-taken', 33]])
    expect(button('Put back')).toBeDefined()
  })

  it('takes for a brew that was started without it, once something is ticked', async () => {
    const { wrapper, button } = mountList([line(31, 'Pale Malt')], 'menu')
    expect(button('Take from stock')!.attributes('disabled')).toBeUndefined()
    await wrapper.get('input[type="checkbox"]').setValue(false)
    expect(button('Take from stock')!.attributes('disabled')).toBeDefined()
  })

  it('says when the stock could not be read, and tries again', async () => {
    const { wrapper, state, button } = mountList([], 'menu', { failed: true })
    expect(wrapper.text()).toContain('Your stock could not be read.')
    await button('Try again')!.trigger('click')
    expect(state.events).toEqual([['retry']])
  })
})
