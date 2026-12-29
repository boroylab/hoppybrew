/** The calendar names its days and its month in the app's language. */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { setLanguage } from '@/lib/translate'
import CalendarPage from '@/pages/calendar.vue'

const slot = { template: '<div><slot /></div>' }
const STUBS = { Icon: true, NuxtLink: slot, Card: slot, CardHeader: slot, CardTitle: slot, CardContent: slot, Badge: slot, Button: slot }

async function textIn(language: 'en' | 'cs' | 'sk') {
  setLanguage(language)
  const wrapper = mount(CalendarPage, { global: { stubs: STUBS } })
  await flushPromises()
  const text = wrapper.text()
  wrapper.unmount()
  return text
}

describe('the calendar', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 26, 12) })
    vi.stubGlobal('definePageMeta', () => {})
    vi.stubGlobal('useRouter', () => ({ push: vi.fn() }))
    vi.stubGlobal('useBatches', () => ({ batches: ref([]), error: ref(null), fetchAll: vi.fn(async () => []), fetchBatchDates: vi.fn(async () => ({})) }))
    vi.stubGlobal('useInventoryLedger', () => ({ fetchOrderItems: vi.fn(async () => []) }))
  })
  afterEach(() => {
    setLanguage('en')
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('is as it was in English', async () => {
    const text = await textIn('en')
    expect(text).toContain('December 2026')
    expect(text).toMatch(/Mon\s*Tue\s*Wed\s*Thu\s*Fri\s*Sat\s*Sun/)
  })

  it('has Czech and Slovak days and months', async () => {
    const czech = await textIn('cs')
    expect(czech).toContain('prosinec 2026')
    expect(czech).toMatch(/po\s*út\s*st\s*čt\s*pá\s*so\s*ne/)
    const slovak = await textIn('sk')
    expect(slovak).toContain('december 2026')
    expect(slovak).toMatch(/po\s*ut\s*st\s*št\s*pi\s*so\s*ne/)
  })
})
