/** Record Usage asks for the batch by the name a brewer knows, not by a number only the address has (#462). */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { ref } from 'vue'

const BATCHES = [
  { id: 1, batch_name: 'American IPA', batch_number: 1, status: 'complete', brew_date: '2026-09-01', created_at: '2026-08-30T10:00:00' },
  { id: 2, batch_name: 'Hefeweizen', batch_number: 1, status: 'fermenting', brew_date: '2026-11-20', created_at: '2026-11-01T10:00:00' },
  { id: 4, batch_name: 'Porter', batch_number: 5, status: 'complete', brew_date: '2026-12-10', created_at: '2026-12-01T10:00:00' },
  { id: 3, batch_name: 'Batch', batch_number: 2, status: 'planning', created_at: '2026-12-05T10:00:00', recipe: { name: 'American IPA' } },
]
const fetchAll = vi.fn(async () => {})
vi.mock('@/composables/useBatches', () => ({ useBatches: () => ({ batches: ref(BATCHES), fetchAll }) }))

const { default: InventoryUsageDialog } = await import('@/components/inventory/manage/InventoryUsageDialog.vue')

afterEach(() => { document.body.innerHTML = '' })

it('offers the batches by name and number, those going on first, and books on the one picked', async () => {
  const form = { stock_item_id: 4, quantity: 1, unit: 'g' } as Record<string, unknown>
  mount(InventoryUsageDialog, {
    props: { open: true, form: form as any, item: { id: 4, name: 'Cascade' } as any },
    attachTo: document.body,
    global: { stubs: { Icon: true } },
  })
  await flushPromises()
  expect(fetchAll).toHaveBeenCalledTimes(1)

  const box = document.querySelector<HTMLElement>('#usage-batch')!
  expect(box.textContent).toContain('No batch')
  box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
  await flushPromises()
  const options = [...document.querySelectorAll<HTMLElement>('[role="option"]')]
  expect(options.map((option) => option.textContent!.trim().split(' · ')[0])).toEqual([
    'No batch', 'American IPA #2', 'Hefeweizen #1', 'Porter #5', 'American IPA #1',
  ])
  options[1]!.dispatchEvent(new Event('pointerup', { bubbles: true }))
  await flushPromises()
  expect(form.batch_id).toBe(3)
})
