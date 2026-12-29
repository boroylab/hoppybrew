/**
 * A label without `for` names the box after it, so a tap on the label goes to
 * the box and a screen reader says what the box is for.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { defineComponent, nextTick } from 'vue'

import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

const show = async (template: string) => {
  const wrapper = mount(defineComponent({ components: { UiInput: Input, UiLabel: Label }, template }), { attachTo: document.body })
  await nextTick()
  return wrapper
}
const names = (root: Element) =>
  [...root.querySelectorAll<HTMLInputElement>('input, textarea, button')].map((box) => box.labels?.[0]?.textContent ?? null)

describe('Label', () => {
  it('names the box that follows it, each its own', async () => {
    const wrapper = await show(`<div>
      <div><UiLabel>Quantity</UiLabel><UiInput type="number" /></div>
      <div><UiLabel>Supplier</UiLabel><div><button role="combobox">Choose</button></div></div>
      <UiLabel>Reason</UiLabel><UiInput /><UiLabel>Notes</UiLabel><textarea /></div>`)
    expect(names(wrapper.element)).toEqual(['Quantity', 'Supplier', 'Reason', 'Notes'])
    wrapper.unmount()
  })

  it('leaves one that is tied already, and one over a group of buttons', async () => {
    const wrapper = await show(`<div>
      <div><UiLabel for="size">Size</UiLabel><UiInput id="size" /></div>
      <div><UiLabel>Kind</UiLabel><div><button>None</button></div></div></div>`)
    expect(names(wrapper.element)).toEqual(['Size', null])
    expect(wrapper.find('input').attributes('id')).toBe('size')
    wrapper.unmount()
  })
})
