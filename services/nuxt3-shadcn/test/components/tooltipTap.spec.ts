/**
 * The question marks beside the figures open on a tap. radix opens a tooltip
 * for a mouse and for the keyboard only, so on a phone they did nothing.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { defineComponent, nextTick } from 'vue'

import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'

const Help = defineComponent({
  components: { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger },
  template: `<TooltipProvider><Tooltip>
    <TooltipTrigger as-child><button type="button">?</button></TooltipTrigger>
    <TooltipContent>Water for mashing</TooltipContent>
  </Tooltip></TooltipProvider>`,
})

const press = async (button: HTMLElement, pointerType: string) => {
  button.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerType }))
  document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerType }))
  button.click()
  await new Promise((resolve) => setTimeout(resolve, 5))
  await nextTick()
}

describe('a tooltip on a touch screen', () => {
  it('opens on a tap and closes on the next one', async () => {
    const wrapper = mount(Help, { attachTo: document.body })
    const button = wrapper.find('button').element
    await press(button, 'touch')
    expect(document.body.textContent).toContain('Water for mashing')
    await press(button, 'touch')
    expect(wrapper.find('button').attributes('data-state')).toBe('closed')
    wrapper.unmount()
  })

  it('is left to the mouse otherwise: a click does not open it', async () => {
    const wrapper = mount(Help, { attachTo: document.body })
    await press(wrapper.find('button').element, 'mouse')
    expect(wrapper.find('button').attributes('data-state')).toBe('closed')
    wrapper.unmount()
  })
})
