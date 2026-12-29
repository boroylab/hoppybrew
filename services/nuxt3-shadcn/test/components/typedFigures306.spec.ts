/**
 * A figure typed on brew day and not saved went with "Start Fermentation",
 * "Must is ready", a closed card or a link, without a word (#306).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, h } from 'vue'

import BatchBrewingPhase from '@/components/batch/BatchBrewingPhase.vue'
import BrewDayStepCard from '@/components/batch/brewday/BrewDayStepCard.vue'
import BrewDayVolumePrompt from '@/components/batch/BrewDayVolumePrompt.vue'
import MustPrepareStep from '@/components/batch/must/MustPrepareStep.vue'
import { __resetBatchOutbox } from '@/composables/useBatchOutbox'
import type { ConfirmRequest } from '@/components/ConfirmDialog.vue'
import { answerQuestions } from '@/lib/askFirst'
import { somethingUnsaved } from '@/lib/unsavedForms'

const BATCH = { id: 12, batch_name: 'Batch 12', status: 'brewing', measured_og: null as number | null, fermenter_volume_l: null as number | null }
let puts: Array<Record<string, unknown>>
let refusal: string | null
let asked: ConfirmRequest[]
let answer: boolean
let stopAnswering: () => void
let wrapper: VueWrapper

beforeEach(() => {
  localStorage.clear()
  __resetBatchOutbox()
  puts = []
  refusal = null
  asked = []
  answer = false
  stopAnswering = answerQuestions((question) => {
    asked.push(question)
    return answer
  })
  vi.stubGlobal('fetch', vi.fn(async (_url: unknown, init: RequestInit = {}) => {
    const reply = (status: number, body: unknown) => ({ ok: status < 400, status, statusText: '', json: async () => body })
    if (init.method !== 'PUT') return reply(200, [])
    const { base: _, ...body } = JSON.parse(String(init.body))
    puts.push(body)
    return refusal ? reply(422, { detail: refusal }) : reply(200, { ...BATCH, ...body })
  }))
})
afterEach(() => {
  wrapper.unmount()
  stopAnswering()
  vi.unstubAllGlobals()
})

/** The brew day with its two boxes, in place of all its cards. */
const Boxes = defineComponent({
  props: ['batch'],
  setup: (props) => () => ['measured_og', 'fermenter_volume_l'].map((volumeKey) =>
    h(BrewDayVolumePrompt, { batch: props.batch, volumeKey: volumeKey as 'measured_og' })),
})
const brewing = async () => {
  wrapper = mount(BatchBrewingPhase, {
    props: { batch: BATCH as never },
    global: { stubs: { BatchBrewDayWorkflow: Boxes, Icon: true } },
  })
  await flushPromises()
}
const type = (key: string, text: string) => wrapper.get(`[data-testid="brewday-volume-input-${key}"]`).setValue(text)
const start = async () => {
  await wrapper.get('[data-testid="start-fermentation"]').trigger('click')
  await flushPromises()
}

describe('Start Fermentation', () => {
  it('saves every figure that is typed, then goes on', async () => {
    await brewing()
    await type('measured_og', '1.052')
    await type('fermenter_volume_l', '19,5')
    await start()
    expect(puts).toEqual([{ measured_og: 1.052 }, { fermenter_volume_l: 19.5 }])
    expect(asked).toEqual([])
    expect(wrapper.emitted('start-fermentation')).toHaveLength(1)
  })

  it('sends nothing when nothing is typed', async () => {
    await brewing()
    await start()
    expect(puts).toEqual([])
    expect(wrapper.emitted('start-fermentation')).toHaveLength(1)
  })

  it('asks about a figure that cannot be saved, and goes on without it only after a yes', async () => {
    await brewing()
    await type('measured_og', 'about 50')
    await start()
    expect(asked).toHaveLength(1)
    expect(asked[0]).toMatchObject({ title: 'Go on without this figure?', confirmLabel: 'Go on without it', cancelLabel: 'Correct it' })
    expect(wrapper.emitted('start-fermentation')).toBeUndefined()
    expect(wrapper.find('[data-testid="brewday-volume-error-measured_og"]').exists()).toBe(true)
    expect(somethingUnsaved.value).toBe(true)

    answer = true
    await start()
    expect(puts).toEqual([])
    expect(wrapper.emitted('start-fermentation')).toHaveLength(1)
    // Let go of: leaving the page does not ask about it again.
    expect(somethingUnsaved.value).toBe(false)
  })

  it('gives the server\'s reason when it refuses the figure', async () => {
    refusal = 'More than the kettle holds.'
    await brewing()
    await type('fermenter_volume_l', '190')
    await start()
    expect(asked[0]!.description).toContain('More than the kettle holds.')
    expect(wrapper.emitted('start-fermentation')).toBeUndefined()
  })
})

describe('leaving the page', () => {
  it('asks while a figure is typed, not once it is saved or waits on this device', async () => {
    await brewing()
    expect(somethingUnsaved.value).toBe(false)
    await type('measured_og', '1.052')
    expect(somethingUnsaved.value).toBe(true)
    await wrapper.get('[data-testid="brewday-volume-save-measured_og"]').trigger('click')
    await flushPromises()
    expect(somethingUnsaved.value).toBe(false)

    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('offline') }))
    await type('measured_og', '1.054')
    await wrapper.get('[data-testid="brewday-volume-save-measured_og"]').trigger('click')
    await flushPromises()
    expect(somethingUnsaved.value).toBe(false)
  })

  it('asks about half a quick note', async () => {
    await brewing()
    await wrapper.get('[data-testid="brew-log-quick-note"]').setValue('Mash was sticky')
    expect(somethingUnsaved.value).toBe(true)
  })
})

it('"Must is ready" saves the volume and the OG first', async () => {
  wrapper = mount(MustPrepareStep, {
    props: { batch: BATCH as never, state: { volumesRecordedAt: {} } as never, rows: [], record: null },
    global: { stubs: { Icon: true } },
  })
  await type('measured_og', '1.058')
  await wrapper.get('[data-testid="must-prepare-record"]').trigger('click')
  await flushPromises()
  expect(puts).toEqual([{ measured_og: 1.058 }])
  expect(wrapper.emitted('done')).toHaveLength(1)
})

it('a step card that is closed and opened again still has what was typed', async () => {
  wrapper = mount(BrewDayStepCard, {
    props: { icon: 'x', label: 'Boil', open: false },
    slots: { default: '<input id="figure">' },
    global: { stubs: { Icon: true } },
  })
  expect(wrapper.find('#figure').exists()).toBe(false)
  await wrapper.setProps({ open: true })
  await wrapper.get('#figure').setValue('57')
  await wrapper.setProps({ open: false })
  // What v-show sets. isVisible() asks for the computed style, which is not
  // reliable for a card that is not in the document: it failed once on GitHub.
  expect(wrapper.get('#figure').element.parentElement!.style.display).toBe('none')
  await wrapper.setProps({ open: true })
  expect((wrapper.get('#figure').element as HTMLInputElement).value).toBe('57')
})
