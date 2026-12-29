/**
 * What the brew day says about what is not saved (#211, #212), on the whole
 * page: the box, the block on top, and the choice between two devices.
 */
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import { __resetBatchOutbox, useBatchOutbox } from '@/composables/useBatchOutbox'
import { useToast } from '@/composables/useToast'
import { batchServer } from '../utils/batchServer'
import { specGlobals } from '../utils/specGlobals'

const OG = 'measured_og'
let server: ReturnType<typeof batchServer>
let page: VueWrapper | null = null

async function open() {
  page?.unmount()
  __resetBatchOutbox()
  page = mount(BrewDayWorkflow, {
    props: { batch: structuredClone(server.batch) as never },
    global: { stubs: { Icon: true, BatchProfileTemperatureChart: true, Checkbox: true, Textarea: true } },
  })
  await flushPromises()
  return page
}
const at = (id: string) => page!.find(`[data-testid="${id}"]`)
const box = () => (at(`brewday-volume-input-${OG}`).element as HTMLInputElement).value
async function record(value: string) {
  await at(`brewday-volume-input-${OG}`).setValue(value)
  await at(`brewday-volume-save-${OG}`).trigger('click')
  await flushPromises()
}
async function press(text: string) {
  await page!.findAll('button').find((button) => button.text() === text)!.trigger('click')
  await flushPromises()
}

beforeEach(async () => {
  localStorage.clear()
  specGlobals.clearNuxtState?.()
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: { info: vi.fn() } }))
  useToast().clear()
  server = batchServer({
    id: 5,
    [OG]: null,
    // On the Chilling card, where the OG is asked for.
    brew_day_state: { boilStartedAt: '2026-12-26T08:00:00.000Z', chillTemp: 30 },
  })
  specGlobals.fetch = vi.fn(server.fetch)
})
afterEach(() => {
  page?.unmount()
  page = null
  localStorage.clear()
  vi.restoreAllMocks()
})

it('says nothing while saving goes as it should', async () => {
  await open()
  await record('1.052')
  expect(server.batch[OG]).toBe(1.052)
  expect(at('brewday-unsaved').exists()).toBe(false)
  expect(at(`brewday-volume-recorded-${OG}`).text()).toContain('1.052')
})

it('names what waits for the connection, also after a reload, until it is saved', async () => {
  await open()
  server.online = false
  await record('1.052')
  expect(at('brewday-waiting').text()).toContain('Not saved yet: Original gravity (OG)')
  expect(at('brewday-waiting').text()).toContain('Kept on this device')
  expect(at(`brewday-volume-unsaved-${OG}`).text()).toBe('Not saved yet')
  expect(at(`brewday-volume-recorded-${OG}`).text()).toBe('not recorded')

  await open()
  expect(box()).toBe('1.052')
  expect(at(`brewday-volume-unsaved-${OG}`).exists()).toBe(true)

  server.online = true
  await useBatchOutbox().sendAll()
  await page!.setProps({ batch: structuredClone(server.batch) as never })
  await flushPromises()
  expect(server.batch[OG]).toBe(1.052)
  expect(at('brewday-unsaved').exists()).toBe(false)
  expect(at(`brewday-volume-unsaved-${OG}`).exists()).toBe(false)
  expect(at(`brewday-volume-recorded-${OG}`).text()).toContain('1.052')
})

it.each([
  ['Keep 1.048 (other device)', 1.048],
  ['Keep 1.052 (this device)', 1.052],
])('shows both figures when two devices recorded one, and takes "%s"', async (choice, end) => {
  await open()
  server.elsewhere({ [OG]: 1.048 })
  await record('1.052')
  expect(server.batch[OG]).toBe(1.048)
  expect(at(`brewday-choice-${OG}`).text()).toContain('Original gravity (OG): changed on another device too')

  await press(choice)
  await page!.setProps({ batch: structuredClone(server.batch) as never })
  await nextTick()
  expect(server.batch[OG]).toBe(end)
  expect(box()).toBe(String(end))
  expect(at('brewday-unsaved').exists()).toBe(false)
})
