/**
 * The stock check on New Batch says how much is missing, and compares grams of
 * a yeast with packs of it only when it can (#268).
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import InventoryAvailabilityCheck from '@/components/batch/InventoryAvailabilityCheck.vue'

const LINE = {
  inventory_item_id: 1, inventory_item_type: 'hop', name: 'Citra', unit: 'g',
  available_quantity: 40, required_quantity: 60, is_available: false, warning_level: 'out_of_stock',
}

afterEach(() => vi.unstubAllGlobals())

const shown = async (line: object) => {
  vi.stubGlobal('useInventory', () => ({
    checkInventoryAvailability: async () => ({ data: ref([{ ...LINE, ...line }]), error: ref(null) }),
  }))
  const wrapper = mount(InventoryAvailabilityCheck, { props: { recipeId: 1 }, global: { stubs: { Icon: true } } })
  await flushPromises()
  return wrapper.text()
}

it('says how much is missing', async () => {
  expect(await shown({})).toContain('20 g missing')
  expect(await shown({ available_quantity: 0 })).not.toContain('missing')
})

it('has words for an ingredient without a name', async () => {
  expect(await shown({ name: null })).toContain('Unnamed ingredient')
})

it('names both units when they cannot be compared', async () => {
  const text = await shown({
    inventory_item_type: 'yeast', required_quantity: 11.5, available_quantity: 2, available_unit: 'pkg',
    is_available: true, warning_level: null,
  })
  expect(text).toContain('11.5 g')
  expect(text).toContain('2 pkg')
  expect(text).toContain('In Inventory')
})

it('says that the stock could not be checked, instead of nothing at all', async () => {
  let failed = true
  vi.stubGlobal('useInventory', () => ({
    checkInventoryAvailability: async () =>
      failed ? { data: ref(null), error: ref('It broke.') } : { data: ref([LINE]), error: ref(null) },
  }))
  const wrapper = mount(InventoryAvailabilityCheck, { props: { recipeId: 1 }, global: { stubs: { Icon: true } } })
  await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toContain('It broke.')
  failed = false
  await wrapper.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  expect(wrapper.text()).toContain('Citra')
})

it('asks for the size in the box, and shows the last one typed (#354)', async () => {
  vi.useFakeTimers()
  const asked: unknown[] = []
  const answers: ((line: object) => void)[] = []
  vi.stubGlobal('useInventory', () => ({
    checkInventoryAvailability: (_recipe: string, size?: number) => {
      asked.push(size)
      return new Promise((resolve) => {
        answers.push((line) => resolve({ data: ref([{ ...LINE, ...line }]), error: ref(null) }))
      })
    },
  }))
  const wrapper = mount(InventoryAvailabilityCheck, { props: { recipeId: 1, batchSize: 20 }, global: { stubs: { Icon: true } } })
  answers[0]({ required_quantity: 60 })
  await flushPromises()
  for (const size of [4, 40, 45]) {
    await wrapper.setProps({ batchSize: size })
    if (size !== 4) await vi.advanceTimersByTimeAsync(300)
  }
  answers[2]({ required_quantity: 135 })
  answers[1]({ required_quantity: 120 })
  await flushPromises()
  expect(asked).toEqual([20, 40, 45])
  expect(wrapper.text()).toContain('Required: 135 g')
  vi.useRealTimers()
})
