import { mount } from '@vue/test-utils'
import { defineComponent, nextTick, ref } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import { Input } from '@/components/ui/input'

/** The box as a form has it: `<Input type="number" v-model.number="...">`. */
const form = (start: unknown, attrs = '', heard = vi.fn()) => {
  const value = ref(start)
  const wrapper = mount(
    defineComponent({
      components: { NumberBox: Input },
      setup: () => ({ value, heard }),
      template: `<NumberBox id="box" v-model.number="value" type="number" ${attrs} @input="heard(value)" @change="heard('change')" />`,
    }),
    { attachTo: document.body }
  )
  const box = wrapper.get('input')
  return { value, box, el: box.element as HTMLInputElement, heard, wrapper }
}

describe('the number box (#257)', () => {
  it('gives the form the number, however the decimal is written', async () => {
    const { value, box, el, heard } = form(null)
    await box.setValue('5,4')
    expect(value.value).toBe(5.4)
    // What was typed stays as it was written, and the form's own listener
    // already sees the new figure.
    expect(el.value).toBe('5,4')
    expect(heard.mock.calls[0]).toEqual([5.4])
    await box.setValue('5.6')
    expect(value.value).toBe(5.6)
  })

  it('keeps what it had when something unreadable is typed', async () => {
    const { value, box, el } = form(20)
    await box.setValue('20x')
    expect(el.value).toBe('20')
    expect(value.value).toBe(20)
  })

  it("gives '' for an empty box and 0 for a 0", async () => {
    const { value, box, el } = form(20)
    await box.setValue('')
    expect(value.value).toBe('')
    await box.setValue('0')
    expect(value.value).toBe(0)
    await box.setValue('-')
    expect([value.value, el.value]).toEqual(['', '-'])
    await box.trigger('blur')
    expect(el.value).toBe('')
  })

  it('shows a figure set by the form', async () => {
    const { value, el } = form(20)
    value.value = 4.5
    await nextTick()
    expect(el.value).toBe('4.5')
    value.value = null
    await nextTick()
    expect(el.value).toBe('')
  })

  it("isn't the browser's own number box, which the wheel changes", () => {
    const { box } = form(20)
    expect(box.attributes('type')).toBe('text')
    expect(box.attributes('inputmode')).toBe('decimal')
    expect(box.attributes('role')).toBe('spinbutton')
    expect(box.attributes('aria-valuenow')).toBe('20')
  })

  it('goes up and down with the arrow keys, and the form hears of it', async () => {
    const { value, box, heard } = form(1.05, 'step="0.001" min="1.049"')
    await box.trigger('keydown', { key: 'ArrowDown' })
    expect(value.value).toBe(1.049)
    expect(heard).toHaveBeenLastCalledWith('change')
    await box.trigger('keydown', { key: 'ArrowDown' })
    expect(value.value).toBe(1.049)
    await box.trigger('keydown', { key: 'ArrowUp' })
    expect(value.value).toBe(1.05)
  })

  it('keeps a form from being sent with a figure outside its limits', async () => {
    const { box, el } = form(20, 'min="0" max="100" step="1"')
    expect(el.checkValidity()).toBe(true)
    for (const [typed, message] of [['-1', 'The smallest value here is 0.'], ['101', 'The largest value here is 100.'], ['2,5', 'Enter a whole number.']]) {
      await box.setValue(typed)
      expect(el.validationMessage).toBe(message)
    }
    await box.setValue('')
    expect(el.checkValidity()).toBe(true)
  })

  it('understands a gravity without its point, and shows what it took it for (#252)', async () => {
    const { value, box, el } = form('', 'gravity')
    await box.setValue('1050')
    expect(value.value).toBe(1.05)
    expect(el.value).toBe('1050')
    expect(el.checkValidity()).toBe(true)
    await box.trigger('blur')
    expect(el.value).toBe('1.050')
    expect(value.value).toBe(1.05)
    await box.setValue('1,012')
    await box.trigger('blur')
    expect([value.value, el.value]).toEqual([1.012, '1,012'])
    await box.setValue('50')
    expect(value.value).toBe(50)
    expect(el.validationMessage).toBe('Write the gravity like 1.050.')
  })

  it('leaves 1050 alone in a box for anything else', async () => {
    const { value, box, el } = form('')
    await box.setValue('1050')
    await box.trigger('blur')
    expect([value.value, el.value]).toEqual([1050, '1050'])
  })
})
