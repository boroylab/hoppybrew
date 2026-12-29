/** "Print Brew Sheet" prints a sheet of its own, once everything on it is read (#467). */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import BrewSheet from '@/components/batch/BrewSheet.vue'

afterEach(() => vi.unstubAllGlobals())

const BATCH = {
  id: 7, batch_name: 'Batch', batch_number: 2, batch_size: 20, status: 'brewing', mash_profile_id: 3, equipment_id: 4,
  recipe: { name: 'Pale Ale', og: 1.05, fg: 1.01, ibu: 38, boil_time: 60 },
  inventory_fermentables: [{ id: 1, name: 'Pale malt', amount: 4.5 }],
}

it('waits for the mash steps, prints, and is gone when the printing is over', async () => {
  let printed = ''
  const print = vi.fn(() => { printed = document.querySelector('[data-testid="brew-sheet"]')!.textContent! })
  vi.stubGlobal('print', print)
  const answer = (body: unknown) => ({ ok: true, status: 200, headers: new Headers(), json: async () => body })
  let answerSteps = (_: unknown) => {}
  vi.stubGlobal('fetch', vi.fn((url: string) => String(url).includes('/mash')
    ? new Promise((resolve) => { answerSteps = resolve })
    : Promise.resolve(answer({ id: 4, name: 'My kettle' }))))

  const wrapper = mount(BrewSheet, { props: { batch: BATCH as any }, attachTo: document.body })
  await flushPromises()
  expect(print).not.toHaveBeenCalled()

  answerSteps(answer([{ id: 1, name: 'Mash in', step_temp: 65, step_time: 60 }]))
  await flushPromises()
  expect(print).toHaveBeenCalledTimes(1)
  for (const text of ['Pale Ale', 'Batch #2', 'My kettle', 'OG 1.050', 'IBU 38', 'Pale malt', '4.5 kg', '65 °C', '60 min']) {
    expect(printed).toContain(text)
  }
  // Nothing to press or to fill in.
  expect(document.querySelectorAll('[data-testid="brew-sheet"] :is(button, input, textarea, select)')).toHaveLength(0)

  window.dispatchEvent(new Event('afterprint'))
  expect(wrapper.emitted('done')).toHaveLength(1)
  wrapper.unmount()
  expect(document.querySelector('[data-testid="brew-sheet"]')).toBeNull()
})
