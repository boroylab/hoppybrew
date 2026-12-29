/**
 * The batch's pages after brew day for a viewer: all there to read, and no
 * button the server refuses (a new reading, the next stage, the volumes, the
 * archive, the pitch time).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import BatchBrewVolumes from '@/components/batch/BatchBrewVolumes.vue'
import BatchCompletedPhase from '@/components/batch/BatchCompletedPhase.vue'
import BatchFermentationPhase from '@/components/batch/BatchFermentationPhase.vue'
import FermentationPlanCard from '@/components/batch/FermentationPlanCard.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { asBatch } from '../utils/batchFixture'
import { specGlobals } from '../utils/specGlobals'
import { examplePlan } from './fermentationPlanFixture'

const { chartSpy } = vi.hoisted(() => ({
  chartSpy: vi.fn((..._args: unknown[]) => ({ destroy: vi.fn(), setOption: vi.fn() })),
}))
vi.mock('@/lib/echarts', () => ({ drawChart: chartSpy }))

const signIn = (role: string) => {
  const { user, loaded } = useCurrentUser()
  user.value = { id: 1, username: 'vic', role } as typeof user.value
  loaded.value = true
}

const READING = { id: 11, source: 'manual', device_id: null, timestamp: '2026-12-06T09:00:00Z', gravity: 1.06, temperature: 19, ph: null }
const answer = (url: string) => {
  if (url.includes('/fermentation/plan')) return examplePlan()
  if (url.includes('/fermentation/readings')) return [READING]
  return url.includes('/chart-data') ? null : []
}

const PAGES = {
  'the readings': async () =>
    mount(FermentationTracker, { props: { batchId: 34 }, global: { stubs: { Icon: true } } }),
  'the fermentation': async () =>
    mount(BatchFermentationPhase, {
      props: { batch: asBatch({ id: 34, status: 'fermenting' }) },
      global: { stubs: { Icon: true, FermentationTracker: true, BatchPackagingSheet: true } },
    }),
  'the finished batch': async () =>
    mount(BatchCompletedPhase, {
      props: { batch: asBatch({ id: 34, status: 'complete' }), history: [] },
      global: { stubs: { Icon: true, BatchTastings: true, BatchBrewVolumesSheet: true, BatchMeasuredResults: true } },
    }),
  'the volumes': async () =>
    mount(BatchBrewVolumes, {
      props: { batch: asBatch({ id: 34, status: 'complete' }) },
      global: { stubs: { Icon: true, BatchBrewVolumesSheet: true } },
    }),
}
const WRITES: Record<keyof typeof PAGES, string[]> = {
  'the readings': ['add-reading'],
  'the fermentation': ['start-conditioning', 'open-packaging-sheet'],
  'the finished batch': ['open-archive-confirm', 'brew-again'],
  'the volumes': ['brew-volumes-edit'],
}

beforeEach(() => {
  localStorage.clear()
  specGlobals.fetch = vi.fn((url: unknown) =>
    Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(answer(String(url))) })
  )
})
afterEach(() => {
  useCurrentUser().user.value = null
})

describe('a batch after brew day', () => {
  it.each(Object.keys(PAGES) as (keyof typeof PAGES)[])('%s: a brewer changes it, a viewer reads it', async (page) => {
    const offered = async (role: string) => {
      signIn(role)
      const wrapper = await PAGES[page]()
      await flushPromises()
      return WRITES[page].filter((button) => wrapper.find(`[data-testid="${button}"]`).exists())
    }
    expect(await offered('brewer')).toEqual(WRITES[page])
    expect(await offered('viewer')).toEqual([])
  })

  it('a viewer reads the pitch time', () => {
    const card = (readOnly: boolean) =>
      mount(FermentationPlanCard, {
        props: { plan: examplePlan(), startedAt: '2026-12-07T17:45:00Z', readOnly },
        global: { stubs: { Icon: true } },
      })
    expect(card(false).find('[data-testid="pitch-time-save"]').exists()).toBe(true)
    const wrapper = card(true)
    expect(wrapper.find('[data-testid="pitch-time-save"]').exists()).toBe(false)
    const box = wrapper.find<HTMLInputElement>('[data-testid="pitch-time"]').element
    expect(box.disabled).toBe(true)
    expect(box.value).not.toBe('')
  })
})
