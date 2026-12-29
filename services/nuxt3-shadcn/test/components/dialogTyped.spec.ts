/**
 * A tap beside a dialog, Escape or its cross threw away what was typed in it.
 * Every dialog asks first now, from one place (`DialogTyped`), and so do Back
 * and a reload.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref, type Ref } from 'vue'
import AskFirst from '@/components/AskFirst.vue'
import OrderEditDialog from '@/components/inventory/order/OrderEditDialog.vue'
import OrderReceiveDialog from '@/components/inventory/order/OrderReceiveDialog.vue'
import OrderShipDialog from '@/components/inventory/order/OrderShipDialog.vue'
import { AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogTitle } from '@/components/ui/alert-dialog'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/textarea'
import { emptyReceiveForm } from '@/composables/shoppingList'
import { somethingUnsaved } from '@/lib/unsavedForms'

let open: Ref<boolean>
let name: Ref<string>
let wrapper: VueWrapper
/** Radix listens for a tap beside the dialog only from the next tick on. */
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

const show = async (kind: 'dialog' | 'sheet', nothingToSave = false, unsaved = false) => {
  open = ref(true)
  name = ref('Kveik')
  const FORM = `
    <input id="name" v-model="name"><textarea id="notes" v-model="notes" />
    <input id="find" type="search"><input id="tick" type="checkbox">
    <button id="save" @click="open = false">Save</button>`
  wrapper = mount(
    defineComponent({
      components: { AskFirst, PlainDialog: Dialog, DialogContent, DialogTitle, AlertDialog, AlertDialogContent, AlertDialogTitle, AlertDialogCancel },
      setup: () => ({ open, nothingToSave, unsaved, name, notes: ref('') }),
      template: (kind === 'dialog'
        ? `<PlainDialog v-model:open="open"><DialogContent :nothing-to-save="nothingToSave"><DialogTitle>Edit</DialogTitle>${FORM}</DialogContent></PlainDialog>`
        : `<AlertDialog v-model:open="open"><AlertDialogContent :nothing-to-save="nothingToSave" :unsaved="unsaved"><AlertDialogTitle>Edit</AlertDialogTitle>${FORM}<AlertDialogCancel>Cancel</AlertDialogCancel></AlertDialogContent></AlertDialog>`
      ) + '<AskFirst />',
    }),
    { attachTo: document.body, global: { stubs: { Icon: true } } }
  )
  await settle()
}

const get = <T extends HTMLElement>(selector: string) => document.querySelector<T>(selector)!
const type = async (selector: string, text: string) => {
  const box = get<HTMLInputElement>(selector)
  box.focus()
  box.value = text
  box.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
}
const escape = async () => {
  document.activeElement!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
  await settle()
}
const tapBeside = async () => {
  document.body.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }))
  await settle()
}
const cross = async () => {
  get('[data-dialog-close-rail] button').click()
  await settle()
}
const question = () => get('[data-testid="confirm-dialog-confirm"]')?.closest<HTMLElement>('[role="alertdialog"]') ?? null
const answer = async (label: string) => {
  ;[...question()!.querySelectorAll('button')].find((b) => b.textContent?.trim() === label)!.click()
  await settle()
}

afterEach(() => {
  wrapper.unmount()
  document.body.innerHTML = ''
})

describe('a box the window itself fills after it opened (#468)', () => {
  it('is not something the brewer typed', async () => {
    await show('dialog')
    get('#name').focus()
    name.value = 'The pack of the shop'
    await settle()
    expect(somethingUnsaved.value).toBe(false)
    await escape()
    expect(question()).toBeNull()
    expect(open.value).toBe(false)
  })

  it('still counts from the first key on', async () => {
    await show('dialog')
    const box = get<HTMLInputElement>('#name')
    box.focus()
    name.value = 'The pack of the shop'
    await settle()
    box.dispatchEvent(new Event('beforeinput', { bubbles: true }))
    await type('#name', 'More')
    expect(somethingUnsaved.value).toBe(true)
    await type('#name', 'The pack of the shop')
    expect(somethingUnsaved.value).toBe(false)
  })
})

describe('a dialog with something typed in it', () => {
  it.each([
    ['Escape', escape],
    ['a tap beside it', tapBeside],
    ['the cross', cross],
  ])('asks after %s, stays with everything in it, and closes after a yes', async (_, leave) => {
    await show('dialog')
    await type('#name', 'Kveik, second pitch')
    await leave()
    expect(question()!.textContent).toContain('Close without saving?')
    expect(open.value).toBe(true)

    await answer('Keep editing')
    expect(question()).toBeNull()
    expect(open.value).toBe(true)
    expect(get<HTMLInputElement>('#name').value).toBe('Kveik, second pitch')

    await leave()
    await answer('Close without saving')
    expect(open.value).toBe(false)
    expect(get('#name')).toBeNull()
  })

  it.each([
    ['Escape', escape],
    ['a tap beside it', tapBeside],
    ['the cross', cross],
  ])('closes at once after %s when nothing was typed', async (_, leave) => {
    await show('dialog')
    await leave()
    expect(question()).toBeNull()
    expect(open.value).toBe(false)
  })

  it('does not ask for a search, a tick, or what was put back', async () => {
    await show('dialog')
    await type('#find', 'cascade')
    get('#tick').click()
    await type('#name', 'Kvei')
    await type('#name', 'Kveik')
    await escape()
    expect(open.value).toBe(false)
  })

  it('asks about what a form chose without a box, such as flavours', async () => {
    await show('sheet', false, true)
    await escape()
    expect(question()?.textContent).toContain('Close without saving?')
    expect(open.value).toBe(true)
  })

  it('does not ask where closing loses nothing', async () => {
    await show('dialog', true)
    await type('#name', '1.050')
    await escape()
    expect(open.value).toBe(false)
  })

  it('asks on Back too, until it is saved', async () => {
    await show('dialog')
    expect(somethingUnsaved.value).toBe(false)
    await type('#notes', 'Smells of oranges')
    expect(somethingUnsaved.value).toBe(true)
    get('#save').click()
    await settle()
    expect(question()).toBeNull()
    expect(open.value).toBe(false)
    expect(somethingUnsaved.value).toBe(false)
  })
})

describe('a sheet with something typed in it', () => {
  it('asks after Escape; Cancel closes it', async () => {
    await show('sheet')
    await type('#notes', 'Smells of oranges')
    await escape()
    await answer('Keep editing')
    expect(open.value).toBe(true)
    ;[...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Cancel')!.click()
    await settle()
    expect(question()).toBeNull()
    expect(open.value).toBe(false)
  })
})

describe('the forms of an order (#461)', () => {
  const emptyOrder = { order_reference: 'R-1', supplier_id: 0, tracking_number: '', expected_delivery: '', notes: '' }
  it.each([
    ['editing', OrderEditDialog, { itemCount: 1, suppliers: [], form: emptyOrder }],
    ['receiving', OrderReceiveDialog, { selectedItem: null, form: emptyReceiveForm() }],
    ['shipping', OrderShipDialog, { description: '', form: { tracking_number: '', expected_delivery: '', notes: '' } }],
  ])('%s asks after a tap beside it, once something was typed', async (_, dialog: any, props) => {
    const parts = await import('@/components/ui/dialog')
    const closed = vi.fn()
    wrapper = mount(
      () => [h(dialog, { ...props, open: true, 'onUpdate:open': closed }), h(AskFirst)],
      { attachTo: document.body, global: { components: { ...parts, Textarea }, stubs: { Icon: true, Select: true, Label: true } } }
    )
    await settle()
    await type('[role="dialog"] textarea', 'One bag was torn')
    await tapBeside()
    expect(question()!.textContent).toContain('Close without saving?')
    expect(closed).not.toHaveBeenCalled()
  })
})
