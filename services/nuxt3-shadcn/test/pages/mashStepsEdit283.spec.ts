/** A mash step keeps its figures and can be corrected (#283). */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import MashProfilePage from '@/pages/profiles/mash/[id].vue'

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
  useRoute: () => ({ params: { id: '7' } }),
}))

const STEPS: Record<string, unknown>[] = [
  { id: 3, name: 'Beta', type: 'Infusion', step_temp: 63, step_time: 45, description: 'First' },
  { id: 4, name: 'Old import', step_temp: null, step_time: null },
]
let sent: { method: string; url: string; body: unknown }[]

beforeEach(() => {
  vi.stubGlobal('definePageMeta', () => undefined)
  sent = []
  vi.stubGlobal('useRouter', () => ({ push: vi.fn() }))
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => p,
    buildUrl: (p: string) => p,
  }))
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    if (method !== 'GET') sent.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
    const body = url.endsWith('/steps') ? structuredClone(STEPS) : url.includes('/auth/me') ? { role: 'brewer' } : { id: 7, name: 'Step mash' }
    return { ok: true, status: 200, statusText: 'OK', json: async () => body }
  }))
})
afterEach(() => vi.unstubAllGlobals())

const mountPage = async () => {
  const wrapper = mount(MashProfilePage, { global: { stubs: { Icon: true, ProfileTemperatureChart: true, ConfirmDialog: true } } })
  await flushPromises()
  return wrapper
}

describe('a profile made from the old Hochkurz template (#308)', () => {
  const note = async (steps: [number, number][]) => {
    const own = STEPS.splice(0, STEPS.length, ...steps.map(([step_temp, step_time], i) => ({ id: i, name: 'Rest', step_temp, step_time })))
    const found = (await mountPage()).find('[data-testid="old-hochkurz"]')
    STEPS.splice(0, STEPS.length, ...own)
    return found.exists() ? found.text() : null
  }

  it('is told which rest is missing, until its steps are changed', async () => {
    expect(await note([[45, 20], [72, 30], [76, 10]])).toContain('no rest at about 63 °C')
    expect(await note([[63, 40], [72, 30], [76, 10]])).toBeNull()
    expect(await note([[63, 40], [71, 35], [76, 10]])).toBeNull()
  })
})

describe('the steps of a mash profile', () => {
  it('saves 66,5 °C for 60 minutes as those figures', async () => {
    const { vm } = (await mountPage()) as any
    vm.openStepForm()
    Object.assign(vm, { stepName: 'Beta', stepTemperature: 66.5, stepTime: 60 })
    await vm.saveStep()
    expect(sent).toEqual([{ method: 'POST', url: '/api/mash/7/steps', body: { name: 'Beta', step_temp: 66.5, step_time: 60 } }])
  })

  it('is added once, however often Save is pressed while it is being saved', async () => {
    const { vm } = (await mountPage()) as any
    vm.openStepForm()
    Object.assign(vm, { stepName: 'Beta', stepTemperature: 63, stepTime: 45 })
    await Promise.all([vm.saveStep(), vm.saveStep()])
    expect(sent.filter(({ method }) => method === 'POST')).toHaveLength(1)
  })

  it('says what is missing and sends nothing', async () => {
    const { vm } = (await mountPage()) as any
    vm.openStepForm()
    vm.stepName = 'Beta'
    await vm.saveStep()
    expect(vm.stepError).toContain('temperature')
    vm.stepTemperature = 66
    await vm.saveStep()
    expect(vm.stepError).toContain('minutes')
    vm.stepTime = 7.5
    await vm.saveStep()
    expect(vm.stepError).toContain('whole')
    expect(sent).toEqual([])
    expect(vm.stepFormOpen).toBe(true)
  })

  it('opens a step with its figures, and changes only that one', async () => {
    const { vm } = (await mountPage()) as any
    vm.openStepForm(vm.steps[0])
    expect([vm.stepName, vm.stepTemperature, vm.stepTime]).toEqual(['Beta', 63, 45])
    vm.stepTemperature = 64
    vm.stepDescription = ''
    await vm.saveStep()
    expect(sent).toEqual([{
      method: 'PUT',
      url: '/api/mash/steps/3',
      body: { name: 'Beta', type: 'Infusion', step_temp: 64, step_time: 45, description: null },
    }])
  })

  it('moves a step to another place, with every step named (#357)', async () => {
    const { vm } = (await mountPage()) as any
    await vm.moveStep(1, -1)
    await vm.moveStep(0, 1)
    const order = { method: 'PUT', url: '/api/mash/7/steps/order', body: { step_ids: [4, 3] } }
    expect(sent).toEqual([order, order])
  })

  it('does not draw a step without a temperature as 0 °C', async () => {
    const { vm } = (await mountPage()) as any
    expect(vm.chartSteps).toEqual([{ name: 'Beta', temperature: 63, hold: 45, ramp: 0 }])
  })
})
