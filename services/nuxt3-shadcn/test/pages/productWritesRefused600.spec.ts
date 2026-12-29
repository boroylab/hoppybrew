/**
 * The product edit page when a save is refused (#600 item 3).
 *
 * `updateProduct` set the shared `loading` and `error`, so a refused save
 * swapped the edit form for an alert. It now rejects with the server's
 * sentence, and the page says it above the form.
 *
 * The real page with the real composables, behind a stubbed `fetch`.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { answerQuestions } from '@/lib/askFirst'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import { useCurrency } from '@/composables/useCurrency'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import EditPage from '@/pages/products/[id]/edit.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const PRODUCTS = [
  { id: 5, supplier_id: 2, name: 'Pilsner', category: 'fermentable', currency: 'EUR', price: 18, in_stock: true, match_status: 'matched', product_url: 'https://x.test/5' },
  { id: 6, supplier_id: 2, name: 'Munich', category: 'fermentable', currency: 'EUR', price: 20, in_stock: true, match_status: 'matched', product_url: 'https://x.test/6' },
]

interface Reply { method: string; path: string; status: number; body?: unknown; hold?: Promise<void> }
let wrapper: VueWrapper<any> | null = null
let fetchMock: ReturnType<typeof vi.fn>
let replies: Reply[]
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }
let push: ReturnType<typeof vi.fn>

const STUBS = {
  Icon,
  NuxtLink,
  Alert: { template: '<div class="alert"><slot /></div>' },
  AlertTitle: { template: '<div><slot /></div>' },
  AlertDescription: { template: '<div class="alert-description"><slot /></div>' },
  Button: { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
}

beforeEach(() => {
  localStorage.clear()
  replies = []
  toast = { success: vi.fn(), error: vi.fn() }
  push = vi.fn()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useSupplierScraper', useSupplierScraper)
  vi.stubGlobal('useCurrency', useCurrency)
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.stubGlobal('useRouter', () => ({ push }))
  vi.stubGlobal('useRoute', () => ({ path: '/products', query: { supplier: '2' }, params: { id: '5' } }))
  answerQuestions(() => true)
  fetchMock = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = new URL(String(input))
    const method = (init.method || 'GET').toUpperCase()
    const i = replies.findIndex((r) => r.method === method && url.pathname === r.path)
    let status = 200
    let body: unknown = {}
    if (i >= 0) {
      const reply = replies.splice(i, 1)[0]
      if (reply.hold) await reply.hold
      status = reply.status
      body = reply.body ?? null
    } else if (url.pathname === '/api/supplier-products') {
      body = { products: PRODUCTS, total: PRODUCTS.length }
    } else if (url.pathname === '/api/suppliers') {
      body = { suppliers: [{ id: 2, name: 'Malt House', country_code: 'CZ' }] }
    } else if (url.pathname === '/api/supplier-products/5') {
      body = PRODUCTS[0]
    } else if (url.pathname.endsWith('/price-history')) {
      body = []
    }
    return { ok: status < 400, status, statusText: '', json: async () => body }
  })
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the product edit page', () => {
  const mountEdit = async () => {
    wrapper = mount(EditPage, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
    await flushPromises()
    return wrapper
  }
  const form = (page: VueWrapper<any>) => page.find('#name')
  const save = async (page: VueWrapper<any>) => {
    const button = page.findAll('button').find((b) => b.text().includes('Save'))!
    await button.trigger('click')
    await flushPromises()
  }

  it('says why a save was refused and keeps the form', async () => {
    const page = await mountEdit()
    expect(form(page).exists()).toBe(true)
    replies.push({ method: 'PUT', path: '/api/supplier-products/5', status: 422, body: { detail: 'Price must be positive' } })
    await save(page)
    expect(page.text()).toContain('Price must be positive')
    expect(form(page).exists()).toBe(true)
    expect(push).not.toHaveBeenCalled()
  })

  it('does not swap the form for a spinner while it saves', async () => {
    const page = await mountEdit()
    let release!: () => void
    replies.push({ method: 'PUT', path: '/api/supplier-products/5', status: 200, body: PRODUCTS[0], hold: new Promise<void>((resolve) => { release = resolve }) })
    await save(page)
    expect(form(page).exists()).toBe(true)
    expect(page.text()).toContain('Saving...')
    release()
    await flushPromises()
    expect(push).toHaveBeenCalledWith('/products/5')
  })
})
