/**
 * Focus after a dialog is back where it was, also when a three-dots menu opened
 * it: then on the dots, as the entry that was pressed is gone. It was nowhere,
 * and the next Tab started at the top of the page.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { defineComponent, ref } from 'vue'

import { AlertDialog, AlertDialogContent, AlertDialogDescription, AlertDialogTitle } from '@/components/ui/alert-dialog'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'

const Page = defineComponent({
  components: {
    AlertDialog, AlertDialogContent, AlertDialogDescription, AlertDialogTitle, UiDialog: Dialog, DialogContent, DialogDescription,
    DialogTitle, DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
  },
  setup: () => ({ edit: ref(false), remove: ref(false) }),
  template: `<div>
    <button id="plain" @click="edit = true">Edit</button>
    <DropdownMenu>
      <DropdownMenuTrigger data-testid="dots">Actions</DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuItem id="menu-edit" @click="edit = true">Edit</DropdownMenuItem>
        <DropdownMenuItem id="menu-remove" @click="remove = true">Delete</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
    <UiDialog v-model:open="edit"><DialogContent id="box">
      <DialogTitle>Edit</DialogTitle><DialogDescription>It</DialogDescription><input /></DialogContent></UiDialog>
    <AlertDialog v-model:open="remove"><AlertDialogContent>
      <AlertDialogTitle>Sure?</AlertDialogTitle><AlertDialogDescription>It</AlertDialogDescription><button>No</button>
    </AlertDialogContent></AlertDialog></div>`,
})

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 10))
}
const byId = (id: string) =>
  id === 'question' ? document.querySelector<HTMLElement>('[role="alertdialog"]')! : document.getElementById(id)!
// The menu gives its button an id of its own.
const dots = () => document.querySelector<HTMLElement>('[data-testid="dots"]')!
const press = async (id: string) => {
  byId(id).focus()
  byId(id).click()
  await settle()
}
const escape = async (id: string) => {
  byId(id).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
  await settle()
}

describe('focus after a dialog', () => {
  it('is on the button that opened it', async () => {
    const wrapper = mount(Page, { attachTo: document.body })
    await press('plain')
    expect(byId('box').contains(document.activeElement)).toBe(true)
    await escape('box')
    expect(document.activeElement?.id).toBe('plain')
    wrapper.unmount()
  })

  it.each([['menu-edit', 'box'], ['menu-remove', 'question']])('is on the three dots after %s', async (entry, dialog) => {
    const wrapper = mount(Page, { attachTo: document.body })
    dots().focus()
    dots().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    await settle()
    await press(entry)
    expect(byId(dialog).contains(document.activeElement)).toBe(true)
    await escape(dialog)
    expect(document.activeElement).toBe(dots())
    wrapper.unmount()
  })
})
