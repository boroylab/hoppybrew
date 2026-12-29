/**
 * A list that could not be read is not an empty one. The calendar said "No
 * upcoming events", a new product "You need to create a supplier first", and
 * the form for a new batch nothing at all, when the server had failed.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Calendar from '@/pages/calendar.vue'
import NewBatch from '@/pages/batches/newBatch.vue'
import NewProduct from '@/pages/products/new.vue'
import Substitutes from '@/pages/references/substitutes.vue'
import Timeline from '@/pages/batches/timeline.vue'
import { useBatches } from '@/composables/useBatches'
import { useCurrency } from '@/composables/useCurrency'
import { useInventoryLedger } from '@/composables/useInventoryLedger'
import { useSupplierScraper } from '@/composables/useSupplierScraper'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRoute: () => ({ params: {}, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))

const PROBLEM = 'Something went wrong on the server. Try again in a minute.'

let broken: boolean
const answer = () =>
  broken
    ? new Response('{"detail":"Internal Server Error"}', { status: 500 })
    : new Response('[]', { status: 200 })

const open = async (page: unknown) => {
  const wrapper = mount(page as never, { global: { stubs: { NuxtLink: { template: '<a><slot /></a>' } } } })
  await flushPromises()
  return wrapper
}
const tryAgain = async (wrapper: Awaited<ReturnType<typeof open>>) => {
  broken = false
  await wrapper.findAll('button').find((b) => b.text() === 'Try again')!.trigger('click')
  await flushPromises()
}

describe('a page whose data could not be loaded', () => {
  beforeEach(() => {
    broken = true
    // Imported by Nuxt itself in the app.
    for (const [name, value] of Object.entries({
      definePageMeta: () => {}, useBatches, useCurrency, useInventoryLedger, useSupplierScraper,
    })) vi.stubGlobal(name, value)
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => answer()))
    vi.stubGlobal('$fetch', vi.fn(async () => {
      if (broken) throw Object.assign(new Error('[GET] "/api/x": 500 Internal Server Error'), { status: 500 })
      return []
    }))
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('the calendar says so, and not that nothing is planned', async () => {
    const page = await open(Calendar)
    expect(page.get('[data-testid="calendar-problem"]').text()).toContain(PROBLEM)
    expect(page.text()).not.toContain('No upcoming events')
    await tryAgain(page)
    expect(page.text()).toContain('No upcoming events')
  })

  it('a new batch says why there is no recipe to choose', async () => {
    const page = await open(NewBatch)
    expect(page.get('[data-testid="new-batch-recipes-problem"]').text()).toContain('Failed to fetch recipes')
    expect(page.find('[data-testid="new-batch-no-recipes"]').exists()).toBe(false)
    await tryAgain(page)
    // Read, and there is none: say what to do first.
    expect(page.find('[data-testid="new-batch-recipes-problem"]').exists()).toBe(false)
    expect(page.get('[data-testid="new-batch-no-recipes"]').text()).toContain('Create a recipe')
  })

  it('a new product does not ask for a supplier first', async () => {
    const page = await open(NewProduct)
    expect(page.text()).toContain('The suppliers could not be loaded')
    expect(page.text()).not.toContain('You need to create a supplier first')
    await tryAgain(page)
    expect(page.text()).toContain('You need to create a supplier first')
  })

  it('the substitution table says it in plain words, and not that there is none', async () => {
    const page = await open(Substitutes)
    expect(page.text()).toContain(PROBLEM)
    expect(page.text()).not.toContain('/api/')
    expect(page.text()).not.toContain('No substitution groups yet')
  })

  it('the timeline does not leave out the days without a word', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      broken = String(url).includes('batch-dates')
      return answer()
    }))
    expect((await open(Timeline)).text()).toContain(PROBLEM)
  })
})
