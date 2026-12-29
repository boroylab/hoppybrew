/**
 * A half-written recipe was gone when another page was tapped (#253). The app
 * asks first; the browser asks before the tab is closed.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'
import { createMemoryHistory, createRouter, RouterView, type Router } from 'vue-router'

import LeaveQuestion from '@/components/LeaveQuestion.vue'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useCurrency } from '@/composables/useCurrency'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { somethingUnsaved, useUnsavedForm, withoutAsking } from '@/lib/unsavedForms'
import NewBatch from '@/pages/batches/newBatch.vue'
import EditProduct from '@/pages/products/[id]/edit.vue'
import NewProduct from '@/pages/products/new.vue'
import EditReference from '@/pages/references/[id].vue'
import NewReference from '@/pages/references/newReferences.vue'
import NewRecipe from '@/pages/recipes/newRecipe.vue'

const Page = { template: '<p>another page</p>' }
let router: Router
let wrapper: VueWrapper

const question = () => document.querySelector('[role="alertdialog"]')
const press = async (label: string) => {
  const button = [...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === label)
  button!.click()
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 0))
  await flushPromises()
}
/** Whether the browser is told to ask when the tab is closed. */
const asksOnClose = () => {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

const mountAt = async (component: object, path = '/form') => {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/form/:id?', component },
      { path: '/other', component: Page },
      { path: '/recipes/:id', component: Page },
    ],
  })
  await router.push(path)
  wrapper = mount(defineComponent({ render: () => [h(RouterView), h(LeaveQuestion)] }), {
    global: { plugins: [router], components: { Input }, stubs: { Icon: true, NuxtLink: true, Loading: true, InventoryAvailabilityCheck: true } },
    attachTo: document.body,
  })
  await flushPromises()
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async (url: unknown, init: RequestInit = {}) => ({
    ok: true,
    status: 200,
    statusText: 'OK',
    json: async () => (init.method === 'POST' && String(url).includes('/recipes') ? { id: 5 } : []),
  })))
})

afterEach(() => {
  wrapper.unmount()
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})

describe('leaving a half-written recipe (#253)', () => {
  it('asks, stays with what was typed, and leaves after a yes', async () => {
    await mountAt(NewRecipe)
    expect(asksOnClose()).toBe(false)
    await wrapper.get('#name').setValue('Harvest Ale')
    expect(asksOnClose()).toBe(true)

    let leaving = router.push('/other')
    await vi.waitFor(() => expect(question()?.textContent).toContain('Leave without saving?'))
    await press('Stay here')
    await leaving
    expect(router.currentRoute.value.path).toBe('/form')
    expect((wrapper.get('#name').element as HTMLInputElement).value).toBe('Harvest Ale')

    leaving = router.push('/other')
    await vi.waitFor(() => expect(question()).not.toBeNull())
    await press('Leave without saving')
    await leaving
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/other')
    // The form is gone, and with it the question.
    expect(somethingUnsaved.value).toBe(false)
    expect(asksOnClose()).toBe(false)
  })

  it('asks nothing of an untouched form, or of one emptied again', async () => {
    await mountAt(NewRecipe)
    await wrapper.get('#name').setValue('H')
    await wrapper.get('#name').setValue('')
    await router.push('/other')
    expect(question()).toBeNull()
    expect(router.currentRoute.value.path).toBe('/other')
  })

  it('goes on to the saved recipe without a question', async () => {
    await mountAt(NewRecipe)
    await wrapper.get('#name').setValue('Harvest Ale')
    await wrapper.get('#batch_size').setValue('20')
    await wrapper.get('#boil_time').setValue('60')
    await press('Save Recipe')
    expect(question()).toBeNull()
    expect(router.currentRoute.value.path).toBe('/recipes/5')
  })

  it('asks nothing when the page moves its own address, and asks again after that', async () => {
    await mountAt(NewRecipe)
    await wrapper.get('#name').setValue('Harvest Ale')
    await withoutAsking(() => router.replace('/other'))
    expect(question()).toBeNull()
    expect(router.currentRoute.value.path).toBe('/other')
    await router.push('/form')
    await wrapper.get('#name').setValue('Harvest Ale')
    const leaving = router.push('/other')
    await vi.waitFor(() => expect(question()).not.toBeNull())
    await press('Stay here')
    await leaving
    expect(router.currentRoute.value.path).toBe('/form')
  })

  it('leaves the page alone when only the query changes', async () => {
    await mountAt(NewRecipe)
    await wrapper.get('#name').setValue('Harvest Ale')
    await router.push('/form?tab=2')
    expect(question()).toBeNull()
    expect(router.currentRoute.value.query.tab).toBe('2')
  })
})

describe('the other forms that are a page of their own (#415)', () => {
  const PRODUCT = { id: 4, name: 'Pale malt', category: 'malt', supplier_id: 2, product_url: 'https://shop.example/1', price: 2 }
  const REFERENCE = { id: 4, name: 'Water', url: 'https://water.example', description: '', category: '' }
  beforeEach(() => {
    vi.stubGlobal('definePageMeta', () => {})
    vi.stubGlobal('useCurrency', useCurrency)
    vi.stubGlobal('useSupplierScraper', useSupplierScraper)
    vi.stubGlobal('useRoute', () => router.currentRoute.value)
    vi.stubGlobal('useRouter', () => router)
    vi.stubGlobal('fetch', vi.fn(async (url: unknown) => ({
      ok: true, status: 200, statusText: 'OK',
      json: async () =>
        /references\/4$/.test(String(url)) ? REFERENCE : /products\/4$/.test(String(url)) ? PRODUCT
        : /suppliers/.test(String(url)) ? { suppliers: [{ id: 2, name: 'A shop' }] }
        : /recipes/.test(String(url)) ? [{ id: 1, name: 'Porter', batch_size: 19 }] : [],
    })))
  })

  it.each([
    ['a new product', NewProduct, '/form'],
    ['a product', EditProduct, '/form/4'],
    ['a new reference', NewReference, '/form'],
    ['a reference', EditReference, '/form/4'],
    ['a new batch', NewBatch, '/form?recipe=1'],
  ])('ask about %s only when something was typed', async (_what, component, path) => {
    await mountAt(component, path)
    const box = wrapper.get(component === NewBatch ? '#batch_name' : '#name')
    expect(somethingUnsaved.value).toBe(false)
    await box.setValue('Something else')
    const leaving = router.push('/other')
    await vi.waitFor(() => expect(question()?.textContent).toContain('Leave without saving?'))
    await press('Leave without saving')
    await leaving
    expect(router.currentRoute.value.path).toBe('/other')
  })
})

describe('a form in a dialog', () => {
  it('counts from what it opened with, and only while it is open', async () => {
    const open = ref(false)
    const form = ref({ amount: 1 })
    await mountAt({
      setup() {
        useUnsavedForm(() => form.value, () => open.value)
        return () => h('div')
      },
    })
    form.value = { amount: 25 }
    open.value = true
    await nextTick()
    expect(somethingUnsaved.value).toBe(false)
    form.value.amount = 30
    expect(somethingUnsaved.value).toBe(true)
    open.value = false
    expect(somethingUnsaved.value).toBe(false)
  })

  it('goes on without a question when it saved and closed in the same moment', async () => {
    const open = ref(true)
    await mountAt({
      components: { EditDialog: Dialog, DialogContent, DialogTitle },
      setup: () => ({ open }),
      template: '<EditDialog v-model:open="open"><DialogContent><DialogTitle>Edit</DialogTitle><input id="typed"></DialogContent></EditDialog>',
    })
    const box = document.querySelector<HTMLInputElement>('#typed')!
    box.value = 'Harvest Ale'
    box.dispatchEvent(new Event('input', { bubbles: true }))
    expect(somethingUnsaved.value).toBe(true)
    open.value = false
    await router.push('/other')
    expect(question()).toBeNull()
    expect(router.currentRoute.value.path).toBe('/other')
  })
})
