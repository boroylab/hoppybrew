/**
 * A beer that stopped too high: what to do about it, and the brewer's word that
 * it is right, on the packaging sheet and while the bottles stand.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import HighFinalGravity from '@/components/batch/fermentation/HighFinalGravity.vue'
import BottleWarning from '@/components/batch/conditioning/BottleWarning.vue'
import type { FermentationState } from '@/composables/useFermentationState'

const STUCK: FermentationState = {
  key: 'stopped_high',
  says: 'The gravity has stopped at 1.020.',
  warning: true,
  advice: 'Check the figure first.',
  gravity: 1.02,
  expected_fg: 1.01,
  right_fg: null,
  can_be_right: true,
  co2_to_come: 5.05,
  measure_again_at: null,
}

function answer(body: unknown, status = 200) {
  const fetch = vi.fn(async (..._args: unknown[]) => ({
    ok: status < 400, status, statusText: '', json: async () => body,
  }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}
const global = { stubs: { Icon: true } }
afterEach(() => vi.unstubAllGlobals())

describe('HighFinalGravity', () => {
  it('says what to do, and saves that the gravity is right', async () => {
    const fetch = answer({ ...STUCK, key: 'finished' })
    const wrapper = mount(HighFinalGravity, { props: { batchId: 7, state: STUCK }, global })
    expect(wrapper.get('[data-testid="stuck-advice"]').text()).toBe('Check the figure first.')
    const button = wrapper.get('[data-testid="fg-is-right"]')
    expect(button.text()).toBe('I know that 1.020 is right for this beer')
    await button.trigger('click')
    await flushPromises()
    const [url, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect([url, init.method, init.body]).toEqual([
      expect.stringContaining('/batches/7/right-final-gravity'), 'PUT', '{"gravity":1.02}',
    ])
    expect(wrapper.emitted('changed')).toHaveLength(1)
  })

  it('stays as it is when that is refused', async () => {
    answer({ detail: 'No' }, 422)
    const wrapper = mount(HighFinalGravity, { props: { batchId: 7, state: STUCK }, global })
    await wrapper.get('[data-testid="fg-is-right"]').trigger('click')
    await flushPromises()
    expect(wrapper.emitted('changed')).toBeUndefined()
  })

  it('takes the word back, and offers nothing to somebody who only looks', async () => {
    const fetch = answer(null, 204)
    const said = { ...STUCK, key: 'finished' as const, warning: false, advice: null, can_be_right: false, right_fg: 1.02 }
    const wrapper = mount(HighFinalGravity, { props: { batchId: 7, state: said }, global })
    expect(wrapper.get('[data-testid="fg-said-right"]').text()).toContain('You said that 1.020')
    await wrapper.get('[data-testid="fg-take-back"]').trigger('click')
    await flushPromises()
    expect((fetch.mock.calls[0] as [string, RequestInit])[1].method).toBe('DELETE')
    expect(wrapper.emitted('changed')).toHaveLength(1)

    const looking = mount(HighFinalGravity, { props: { batchId: 7, state: STUCK, readOnly: true }, global })
    expect(looking.find('button').exists()).toBe(false)
  })
})

describe('BottleWarning', () => {
  it('keeps the warning on the batch and offers the way out below it', async () => {
    answer(STUCK)
    const wrapper = mount(BottleWarning, { props: { batchId: 7, warning: 'About 7.5 volumes.' }, global })
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toBe('About 7.5 volumes.')
    // Bottled already: warming and stirring is no advice any more.
    expect(wrapper.find('[data-testid="stuck-advice"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="fg-is-right"]').exists()).toBe(true)
  })

  it('is only the warning when the sugar alone is too much', async () => {
    answer({ ...STUCK, key: 'finished', warning: false, can_be_right: false })
    const wrapper = mount(BottleWarning, { props: { batchId: 7, warning: 'Too much.' }, global })
    await flushPromises()
    expect(wrapper.find('button').exists()).toBe(false)
  })
})
