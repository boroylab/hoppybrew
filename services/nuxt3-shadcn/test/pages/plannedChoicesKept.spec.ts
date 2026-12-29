/**
 * What is chosen while a batch is planned is saved, or says that it is not
 * (#352): without a connection it stays, on this device, until the server has
 * it; refused, it goes back. Against a server that merges like the real one.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, shallowMount, type VueWrapper } from '@vue/test-utils'
import { ref } from 'vue'
import BatchBrewingPhase from '@/components/batch/BatchBrewingPhase.vue'
import BatchPlanningPhase from '@/components/batch/BatchPlanningPhase.vue'
import BrewDayUnsaved from '@/components/batch/brewday/BrewDayUnsaved.vue'
import WaterProfileCard from '@/components/batch/planning/WaterProfileCard.vue'
import { preloadBatchPhases } from '@/components/batch/phaseChunks'
import { useApi } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useBatchFermentationProfile } from '@/composables/useBatchFermentationProfile'
import { __resetBatchOutbox, useBatchOutbox } from '@/composables/useBatchOutbox'
import { useToast } from '@/composables/useToast'
import BatchDetailPage from '@/pages/batches/[id]/index.vue'
import { batchServer } from '../utils/batchServer'
import { specGlobals } from '../utils/specGlobals'

beforeAll(() => preloadBatchPhases())
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))

const BATCH = {
  id: 7, batch_name: 'Porter', batch_number: 12, batch_size: 20, brewer: 'Sam', status: 'planning',
  brew_date: '2026-12-01T09:00:00', recipe: { name: 'Porter', style_id: 3 }, equipment_id: 1,
  mash_profile_id: null, fermentation_profile_id: null, target_water_profile_id: null, water_profile_id: null,
  water_plan: null, yeast_calc_settings: null,
}
let server: ReturnType<typeof batchServer>
let page: VueWrapper | null = null

async function open() {
  page?.unmount()
  specGlobals.clearNuxtState?.()
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
  page = shallowMount(BatchDetailPage, { global: { stubs: { KeepAlive: false } } })
  await flushPromises()
}
const shown = (phase: Parameters<VueWrapper['findComponent']>[0] = BatchPlanningPhase) =>
  (page!.findComponent(phase as never) as unknown as VueWrapper).vm.$attrs.batch as Record<string, any>
async function choose(data: Record<string, unknown>, phase: Parameters<VueWrapper['findComponent']>[0] = BatchPlanningPhase) {
  (page!.findComponent(phase as never) as unknown as VueWrapper).vm.$emit('update-batch', data)
  await flushPromises()
}
const notSaved = () => {
  expect(page!.findComponent(BrewDayUnsaved).props('batchId')).toBe(7)
  return mount(BrewDayUnsaved, { props: { batchId: 7 } }).text()
}
const messages = () => useToast().toasts.value.map(({ title, message }) => `${title}. ${message}`)

beforeEach(() => {
  localStorage.clear()
  __resetBatchOutbox()
  useToast().clear()
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '', normalizePath: (p: string) => p, buildUrl: (p: string) => p,
  }))
  specGlobals.useApi = useApi
  specGlobals.useBatches = useBatches
  specGlobals.useToast = useToast
  specGlobals.useHead = vi.fn()
  server = batchServer(BATCH)
  specGlobals.fetch = vi.fn(server.fetch)
})
afterEach(() => {
  page?.unmount()
  page = null
  localStorage.clear()
  vi.restoreAllMocks()
})

describe('choices made while planning (#352)', () => {
  it('stay without a connection, say so, and are sent when it is back', async () => {
    await open()
    server.online = false
    await choose({ equipment_id: 2 })
    await choose({ target_water_profile_id: 4, water_profile_id: 4 })
    await choose({ yeast_calc_settings: { pitchRate: 0.75 } })
    await choose({ water_plan: { mash_water_l: 15 } })
    await choose({ style_id: 9 })

    const planned = { equipment_id: 2, water_plan: { mash_water_l: 15 }, target_water_profile_id: 4, yeast_calc_settings: { pitchRate: 0.75 }, recipe: { style_id: 9 } }
    expect(shown()).toMatchObject(planned)
    expect(server.batch.equipment_id).toBe(1)
    expect(notSaved()).toContain('Not saved yet: Equipment Profile, Target Brewing Profile, Yeast Calculator, Water, Style')

    // Opened again: only what this device kept is left.
    __resetBatchOutbox()
    server.online = true
    await open()
    expect(shown()).toMatchObject(planned)
    await useBatchOutbox().sendAll()
    await flushPromises()

    expect(server.batch).toMatchObject({
      equipment_id: 2, target_water_profile_id: 4, water_profile_id: 4, yeast_calc_settings: { pitchRate: 0.75 },
      water_plan: { mash_water_l: 15 }, recipe: { style_id: 9 },
    })
    expect(notSaved()).toBe('')
    expect(shown()).toMatchObject({ equipment_id: 2, target_water_profile_id: 4 })
  })

  it('reach the server before the brew day starts, and the brew day has them', async () => {
    await open()
    server.online = false
    await choose({ equipment_id: 2 })
    server.online = true
    const order: string[] = []
    specGlobals.fetch = vi.fn(async (url: unknown, init: RequestInit = {}) => {
      if (init.method === 'PUT') order.push(String(url))
      if (String(url).endsWith('/status')) server.batch = { ...server.batch, status: 'brewing', updated_at: '2026-12-27T10:00:00Z' }
      return server.fetch(String(url).endsWith('/status') ? '/batches/7' : url, String(url).endsWith('/status') ? {} : init)
    })
    page!.findComponent(BatchPlanningPhase).vm.$emit('start-brew')
    await flushPromises()

    expect(order).toEqual(['/batches/7', '/batches/7/status'])
    expect(shown(BatchBrewingPhase).equipment_id).toBe(2)
  })

  it('go back to the saved one when the server refuses, with its reason, one at a time', async () => {
    await open()
    server.online = false
    await choose({ batch_name: 'Robust Porter' })
    await choose({ equipment_id: 2 })
    server.online = true
    server.refuse = (body) => ('equipment_id' in body ? { status: 422, body: { detail: 'No such pot' } } : null)
    await useBatchOutbox().sendAll()
    await flushPromises()

    expect(shown()).toMatchObject({ equipment_id: 1, batch_name: 'Robust Porter' })
    expect(server.batch.batch_name).toBe('Robust Porter')
    expect(messages()).toEqual(['Equipment Profile: not saved. No such pot'])
    expect(notSaved()).toBe('')
  })

  it('give way to what another device chose meanwhile, and say so', async () => {
    await open()
    server.online = false
    await choose({ equipment_id: 2 })
    server.online = true
    server.elsewhere({ equipment_id: 3 })
    await useBatchOutbox().sendAll()
    await flushPromises()

    expect(shown().equipment_id).toBe(3)
    expect(server.batch.equipment_id).toBe(3)
    expect(messages()[0]).toContain('Equipment Profile: changed on another device too')
  })

  it.each([
    ['water_plan', { mash_water_l: 14 }, { mash_water_l: 18, sparge_water_l: 12 }, 'Water'],
    ['yeast_calc_settings', { pitchRate: 0.75 }, { pitchRate: 1.5 }, 'Yeast Calculator'],
  ] as const)('a set of figures gives way as a whole: %s (#427)', async (path, here, there, name) => {
    await open()
    server.online = false
    await choose({ [path]: here })
    server.online = true
    server.elsewhere({ [path]: there })
    await useBatchOutbox().sendAll()
    await flushPromises()

    expect(server.batch[path]).toEqual(there)
    expect(shown()[path]).toEqual(there)
    expect(messages()[0]).toContain(`${name}: changed on another device too`)
  })

  it('so does the style, which is the recipe’s (#427)', async () => {
    await open()
    server.online = false
    await choose({ style_id: 9 })
    server.online = true
    server.elsewhere({ style_id: 5 })
    await useBatchOutbox().sendAll()
    expect(server.batch.recipe.style_id).toBe(5)
    expect(messages()[0]).toContain('Style: changed on another device too')
  })

  it('do not go into a brew day that has started since, and say so (#427)', async () => {
    await open()
    server.online = false
    await choose({ water_plan: { mash_water_l: 14 } })
    await choose({ batch_name: 'Robust Porter' })
    server.online = true
    server.batch = { ...server.batch, status: 'brewing', updated_at: '2026-12-27T10:00:00Z' }
    await useBatchOutbox().sendAll()
    await flushPromises()

    expect(server.batch).toMatchObject({ water_plan: null, batch_name: 'Robust Porter' })
    expect(messages()).toHaveLength(1)
    expect(messages()[0]).toContain('Water: not saved. The batch has gone on to another phase')
    // Typed on the brew day itself, it does.
    await choose({ water_plan: { mash_water_l: 14 } }, BatchBrewingPhase)
    expect(server.batch.water_plan).toEqual({ mash_water_l: 14 })
  })

  it('follow one another without a question, whatever order the server gives the figures in (#427)', async () => {
    await open()
    await choose({ water_plan: { mash_water_l: 14, evap_rate_pct_per_h: 9, batch_size_l: 20 } })
    server.batch = { ...server.batch, water_plan: { mash_water_l: 14, batch_size_l: 20, evap_rate_pct_per_h: 9 } }
    await choose({ water_plan: { mash_water_l: 15, evap_rate_pct_per_h: 9, batch_size_l: 20 } })
    expect(server.batch.water_plan.mash_water_l).toBe(15)
    expect(messages()).toEqual([])
    expect(notSaved()).toBe('')
  })

  it('are sent after signing in again', async () => {
    await open()
    server.refuse = () => ({ status: 401, body: { detail: 'Could not validate credentials' } })
    await choose({ mash_profile_id: 5 })
    expect(shown().mash_profile_id).toBe(5)
    server.refuse = null
    await useBatchOutbox().sendAll()
    expect(server.batch.mash_profile_id).toBe(5)
  })
})

describe('the cards show what the batch has (#352)', () => {
  it('not a water profile this device once stored, and none after a refusal', async () => {
    localStorage.setItem('hoppybrew.batch.7.targetWaterProfileId', '4')
    const card = shallowMount(WaterProfileCard, { props: { batch: BATCH as never } })
    const target = () => (card.vm as unknown as { selectedTargetWaterProfileId: string | null }).selectedTargetWaterProfileId
    await flushPromises()
    expect(target()).toBeNull()
    await card.setProps({ batch: { ...BATCH, target_water_profile_id: 4 } as never })
    expect(target()).toBe('4')
    await card.setProps({ batch: BATCH as never })
    expect(target()).toBeNull()
  })

  it('not a fermentation profile this device once stored, and none after a refusal', async () => {
    localStorage.setItem('hoppybrew.batch.7.fermentationProfileId', '6')
    specGlobals.fetch = vi.fn(async () => ({ ok: true, json: async () => [{ step_order: 1, temperature: 18, duration_days: 7 }] }))
    const batch = ref<{ fermentation_profile_id: number | null }>({ fermentation_profile_id: null })
    const plan = useBatchFermentationProfile(batch, () => {}, (path) => path)
    plan.restoreFermentationSelection()
    expect(plan.selectedFermentationProfileId.value).toBeNull()
    batch.value = { fermentation_profile_id: 6 }
    await flushPromises()
    expect(plan.fermentationTotalDays.value).toBe(7)
    batch.value = { fermentation_profile_id: null }
    await flushPromises()
    expect(plan.selectedFermentationProfileId.value).toBeNull()
    expect(plan.fermentationTotalDays.value).toBe(0)
  })
})
