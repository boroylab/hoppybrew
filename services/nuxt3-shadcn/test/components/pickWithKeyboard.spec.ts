/**
 * What is chosen by a click can be chosen with the keyboard, and Enter does
 * what the focused thing says: the style, equipment, product and stock lists
 * in a window, and the batch page's phases.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import BatchPhaseNavigation from '@/components/batch/BatchPhaseNavigation.vue'
import EquipmentSelectDialog from '@/components/batch/planning/EquipmentSelectDialog.vue'
import StylePickerDialog from '@/components/batch/planning/StylePickerDialog.vue'

enableAutoUnmount(afterEach)

const style = (id: number, name: string) => ({
  id,
  name,
  abv_min: 4,
  abv_max: 6,
  ibu_min: 20,
  ibu_max: 40,
  og_min: 1.04,
  og_max: 1.06,
})

const pickStyle = async (names = ['Pale Ale', 'Porter', 'Pilsner', 'Saison']) => {
  Element.prototype.scrollIntoView = vi.fn()
  const wrapper = mount(StylePickerDialog, {
    attachTo: document.body,
    props: {
      open: true,
      styles: names.map((name, i) => style(i + 1, name)) as never,
      loading: false,
      guidelineSources: [],
      activeSourceIds: new Set<number>(),
      selectedStyle: null,
      recipeStats: { abv: 5, ibu: 30, og: 1.05 } as never,
    },
  })
  await flushPromises()
  return wrapper
}

const press = async (el: Element, key: string) => {
  el.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
  await flushPromises()
}
const chosen = (wrapper: { emitted: (name: string) => unknown[][] | undefined }) =>
  (wrapper.emitted('select') ?? []).map(([picked]) => (picked as { name: string }).name)
const row = (text: string) =>
  [...document.querySelectorAll('[role="button"]')].find((el) => el.textContent?.includes(text))!

describe('the style picker', () => {
  it('lists every style, not the first 50 (#460)', async () => {
    await pickStyle(Array.from({ length: 150 }, (_, i) => `Style ${i + 1}.`))
    expect(row('Style 150.')).toBeTruthy()
  })

  it('goes one style down for one arrow, and Enter takes it once', async () => {
    const wrapper = await pickStyle()
    const search = document.querySelector('input:not([type="checkbox"])')!
    await press(search, 'ArrowDown')
    await press(search, 'Enter')
    expect(chosen(wrapper)).toEqual(['Porter'])
    expect(wrapper.emitted('confirm')).toHaveLength(1)
  })

  it('leaves the style alone when Enter is pressed on Cancel', async () => {
    const wrapper = await pickStyle()
    const cancel = [...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Cancel')!
    await press(cancel, 'Enter')
    expect(chosen(wrapper)).toEqual([])
    expect(wrapper.emitted('confirm')).toBeUndefined()
  })

  it('takes the focused style with Enter, without closing', async () => {
    const wrapper = await pickStyle()
    expect(row('Pilsner').getAttribute('tabindex')).toBe('0')
    await press(row('Pilsner'), 'Enter')
    expect(chosen(wrapper)).toEqual(['Pilsner'])
    expect(wrapper.emitted('confirm')).toBeUndefined()
  })
})

it('equipment is chosen with the space bar', async () => {
  const wrapper = mount(EquipmentSelectDialog, {
    attachTo: document.body,
    props: {
      open: true,
      loading: false,
      profiles: [{ id: '1', name: 'Kettle A' }, { id: '2', name: 'Kettle B' }] as never,
      selectedId: '1',
    },
  })
  await flushPromises()
  expect(row('Kettle A').getAttribute('aria-pressed')).toBe('true')
  await press(row('Kettle B'), ' ')
  expect(chosen(wrapper)).toEqual(['Kettle B'])
})

it('a phase of the batch is opened with Enter, and says its name', async () => {
  const wrapper = mount(BatchPhaseNavigation, { props: { currentPhase: 'fermenting', viewingPhase: null } })
  const brewing = wrapper.get('[data-testid="phase-nav-brewing"]')
  expect(brewing.attributes('tabindex')).toBe('0')
  expect(brewing.attributes('aria-label')).toContain('Brewing')
  await brewing.trigger('keydown', { key: 'Enter' })
  expect(wrapper.emitted('phase-change')).toEqual([['brewing']])
})
