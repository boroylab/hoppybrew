/**
 * Where the brew day's pitching temperature comes from (#260): the batch's
 * yeast, and only for a yeast that does not say, the fermentation plan.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import { installCalculatorApi } from '../utils/calculatorContract'
import { specGlobals } from '../utils/specGlobals'

const chilling = async (overrides: Record<string, unknown>) => {
  const wrapper = mount(BrewDayWorkflow, {
    props: {
      batch: {
        id: 1,
        recipe: { boil_time: 60 },
        fermentation_profile_id: 3,
        // It opens on the chilling card.
        brew_day_state: { chillTemp: 25 },
        ...overrides,
      },
    },
    global: { stubs: { Icon: true, BatchProfileTemperatureChart: true } },
  })
  await flushPromises()
  const text = wrapper.text()
  wrapper.unmount()
  return text
}

describe('BrewDayWorkflow pitching temperature', () => {
  let plan: { status: number; body: unknown }
  beforeEach(() => {
    specGlobals.useNuxtApp = vi.fn(() => ({
      $toast: { info: vi.fn(), success: vi.fn(), error: vi.fn(), warning: vi.fn() },
    }))
    plan = { status: 200, body: { steps: [{ temperature_c: 10 }, { temperature_c: 16 }] } }
    installCalculatorApi({ '/batches/1/fermentation/plan': () => plan })
  })
  afterEach(() => vi.unstubAllGlobals())

  it("keeps chilling a lager at 25 °C, by the yeast's own range", async () => {
    const text = await chilling({
      inventory_yeasts: [{ id: 1, name: 'Lager yeast', min_temperature: 9, max_temperature: 15 }],
    })
    expect(text).toContain('9–15 °C')
    expect(text).toContain('Keep chilling (target ≤ 15°C)')
  })

  it("takes the plan's first step for a yeast that does not say", async () => {
    const text = await chilling({ inventory_yeasts: [{ id: 1, name: 'Lager yeast' }] })
    expect(text).toContain('8–12 °C')
    expect(text).toContain('That is where your fermentation plan starts.')
  })

  it('falls back to a general figure when the plan cannot be had', async () => {
    plan = { status: 500, body: { detail: 'down' } }
    const text = await chilling({ inventory_yeasts: [{ id: 1, name: 'Lager yeast', type: 'Lager' }] })
    expect(text).toContain('8–14 °C')
    expect(text).toContain('general figure for lager yeast')
  })
})
