/** A template starts the same every time (#286). */
import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { FERMENTATION_TEMPLATES } from '@/composables/useFermentationProfiles'
import NewProfilePage from '@/pages/profiles/fermentation/new.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))

it('changing a step of the new profile leaves the template alone', () => {
  const before = structuredClone(FERMENTATION_TEMPLATES)
  const vm = mount(NewProfilePage, { shallow: true }).vm as any
  vm.loadTemplate('ale')
  vm.profile.steps[0].temperature = 30
  vm.addStep()
  expect(FERMENTATION_TEMPLATES).toEqual(before)
  vm.loadTemplate('ale')
  expect(vm.profile.steps).toEqual(before.ale.steps)
})
