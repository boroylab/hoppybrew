/** The mash card of planning: its steps, its chart and its total (#25). */
import { flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { mashStepKey, plannedRamp, toMashActualChartSteps, toMashChartSteps } from '@/composables/brewDayMash'
import { useBatchMashProfile } from '@/composables/useBatchMashProfile'

const REST = { id: 1, name: 'Saccharification', step_temp: 66, step_time: 60, ramp_time: 10 }
const MASH_OUT = { id: 2, name: 'Mash out', step_temp: 78, step_time: 10, ramp_time: 12 }
const TO_BOIL = { id: 3, name: 'Ramp to boil', step_temp: 100, step_time: null, ramp_time: 15 }

const profile = async (steps: unknown[], learned = {}) => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => steps })))
  const mash = useBatchMashProfile(ref({ mash_profile_id: 3 }), () => {}, (path) => path, () => learned)
  mash.restoreMashSelection()
  await flushPromises()
  return mash
}
afterEach(() => vi.unstubAllGlobals())

describe('the mash of a planned batch', () => {
  it('lasts as long as on brew day: with the first ramp, without the ramp to the boil', async () => {
    expect((await profile([REST, MASH_OUT, TO_BOIL])).totalMashTime.value).toBe(92)
  })

  it('keeps a step without a time in the list, and has no total then', async () => {
    const mash = await profile([REST, { ...MASH_OUT, step_time: null }])
    expect(mash.mashSteps.value.map(({ name, time }) => [name, time])).toEqual([['Saccharification', 60], ['Mash out', null]])
    expect(mash.totalMashTime.value).toBeNull()
    expect(mash.mashChartSteps.value).toHaveLength(2)
  })

  it('heats a degree a minute without a ramp time, on brew day as in planning (#322)', async () => {
    const steps = [
      { id: 1, name: 'Protein rest', step_temp: 52, step_time: 10, ramp_time: null },
      { id: 2, name: 'Saccharification', step_temp: 67, step_time: 60, ramp_time: null },
      { id: 3, name: 'Mash out', step_temp: 78, step_time: 10, ramp_time: null },
    ]
    const planned = (await profile(steps)).mashChartSteps.value.map((step) => step.ramp)

    expect(planned).toEqual([0, 15, 11])
    expect(toMashChartSteps(steps, {}).map((step) => step.ramp)).toEqual(planned)
    const measured = { [mashStepKey(steps[0], 0)]: { ramp: null, temp: 53 } }
    expect(toMashActualChartSteps(steps, measured)!.map((step) => step.ramp)).toEqual(planned)
    // A ramp this gear learned comes first, and a typed 0 is a ramp time.
    expect(toMashChartSteps(steps, { '67': { avgMin: 21, n: 2 } })[1].ramp).toBe(21)
    // Planning counts with it too (#333): 10 + 21 + 60 + 11 + 10.
    expect((await profile(steps, { '52': { avgMin: 30, n: 1 }, '67': { avgMin: 21, n: 2 } })).totalMashTime.value).toBe(112)
    expect(plannedRamp([steps[0], { ...steps[1], ramp_time: 0 }], 1)).toBe(0)
  })
})
