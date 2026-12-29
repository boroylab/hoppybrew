/** The calendar over midnight, between its two views, and the timeline's first tab (#454). */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import CalendarPage from '@/pages/calendar.vue'
import TimelinePage from '@/pages/batches/timeline.vue'

const slot = { template: '<div><slot /></div>' }
const global = {
  stubs: {
    Icon: true, NuxtLink: slot, Card: slot, CardHeader: slot, CardTitle: slot, CardContent: slot, Badge: slot,
    Button: { template: '<button><slot /></button>' },
  },
}
let batches: Record<string, unknown>[] = []
let query: Record<string, string> = {}

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRoute: () => ({ params: {}, query }),
  useRouter: () => ({ push: vi.fn() }),
}))

beforeEach(() => {
  batches = []
  query = {}
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useRoute', () => ({ params: {}, query }))
  vi.stubGlobal('useRouter', () => ({ push: vi.fn() }))
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))
  vi.stubGlobal('useBatches', () => ({
    batches: ref(batches), error: ref(null), loading: ref(false), fetchAll: vi.fn(async () => []), fetchBatchDates: vi.fn(async () => ({})),
  }))
  vi.stubGlobal('useInventoryLedger', () => ({ fetchOrderItems: vi.fn(async () => []) }))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const open = async (page: unknown) => {
  const wrapper = mount(page as never, { global })
  await flushPromises()
  return wrapper
}
type Page = Awaited<ReturnType<typeof open>>
const press = async (page: Page, text: string) => {
  await page.findAll('button').find((button) => button.text().trim() === text)!.trigger('click')
}
const MONTH = /(January|February|March|April|May|June|July|August|September|October|November|December) 20\d\d/
const heading = (page: Page) => MONTH.exec(page.text())?.[0]

describe('the calendar', () => {
  it('goes to the new day on Today after midnight', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 31, 22) })
    const page = await open(CalendarPage)
    vi.setSystemTime(new Date(2027, 0, 1, 9))
    await press(page, 'Today')
    expect(heading(page)).toBe('January 2027')
    expect(page.text()).toContain('Today — Friday, 1 January 2027')
    page.unmount()
  })

  it('marks the new day by itself when the page is seen again', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 30, 22) })
    const page = await open(CalendarPage)
    expect(page.text()).toContain('Today — Wednesday, 30 December 2026')
    vi.setSystemTime(new Date(2026, 11, 31, 9))
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()
    expect(page.text()).not.toContain('Today — Wednesday')
    page.unmount()
  })

  it.each([
    ['in a week that starts in December', new Date(2027, 0, 1, 12), 0, 'January 2027'],
    ['in the month one has gone on to', new Date(2026, 11, 27, 12), 4, 'April 2027'],
  ])('comes back from Week to the month it was in, %s', async (_what, now, forward, month) => {
    vi.useFakeTimers({ toFake: ['Date'], now })
    const page = await open(CalendarPage)
    for (let i = 0; i < forward; i++) await page.findAll('button').find((b) => b.html().includes('chevron-right'))!.trigger('click')
    expect(heading(page)).toBe(month)
    await press(page, 'Week')
    await press(page, 'Month')
    expect(heading(page)).toBe(month)
    page.unmount()
  })
})

describe('the timeline of all batches', () => {
  const batch = (id: number, status: string) => ({ id, batch_name: `Batch ${id}`, status, brew_date: '2026-12-01T00:00:00Z' })
  const tab = async () => {
    const page = await open(TimelinePage)
    const chosen = page.findAll('[role="tab"]').find((one) => one.attributes('data-state') === 'active')!.text()
    page.unmount()
    return chosen
  }

  it('opens on the batches in hand, and on all when there is none', async () => {
    batches = [batch(1, 'complete'), batch(2, 'fermenting')]
    expect(await tab()).toBe('Active (1)')
    batches = [batch(1, 'complete')]
    expect(await tab()).toBe('All Batches (1)')
  })

  it('opens where the batch it was asked for is', async () => {
    batches = [batch(1, 'complete'), batch(2, 'fermenting')]
    query = { batch: '1' }
    expect(await tab()).toBe('Completed (1)')
  })
})
