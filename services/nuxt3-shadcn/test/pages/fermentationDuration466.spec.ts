/** "Total duration" of a profile counts the ramps, as the chart beside it and a batch do (#466). */
import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import NewProfilePage from '@/pages/profiles/fermentation/new.vue'
import { fermentationDays } from '@/composables/useFermentationProfiles'
import { buildProfilePoints } from '@/composables/profileTemperatureChart'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))

const step = (duration_days: number, ramp_days: number) => ({
  step_order: 1, name: '', step_type: 'primary', temperature: 18, duration_days, ramp_days,
})

it('is 13 days for holds of 5, 3 and 2 days and ramps of 1 and 2', async () => {
  const wrapper = mount(NewProfilePage, { shallow: true, global: { renderStubDefaultSlot: true } })
  const vm = wrapper.vm as any
  vm.profile.steps = [step(5, 0), step(3, 1), step(2, 2)]
  await wrapper.vm.$nextTick()
  expect(wrapper.text()).toContain('13 days')
  expect(vm.totalDays).toBe(13)
})

it('is where the curve of the chart ends, whatever the first step says about a ramp', () => {
  const steps = [step(5, 4), step(3, 1), step(2, 2)]
  const curve = buildProfilePoints(steps.map((s) => ({ name: s.name, temperature: s.temperature, hold: s.duration_days, ramp: s.ramp_days })))
  expect(fermentationDays(steps)).toBe(13)
  expect(curve.at(-1)!.x).toBe(13)
})

it('counts a box that was emptied as nothing', () => {
  expect(fermentationDays([step(5, 0), { ...step(3, 1), duration_days: '' as unknown as number }])).toBe(6)
  expect(fermentationDays()).toBe(0)
})
