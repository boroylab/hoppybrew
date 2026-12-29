/**
 * The hop schedule optimizer posts grams and litres (T12, GitHub #401).
 *
 * This is the one Tools tab besides Priming that asks the backend, so it is
 * the one that would have 422'd the moment the endpoint was renamed. The test
 * reads the request body that actually goes out, rather than the component's
 * intent: `batch_size_l` and `amount_g`, with no `batch_size_gal` or
 * `amount_oz` anywhere in it.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import HopScheduleOptimizer from '@/components/tools/HopScheduleOptimizer.vue'

const ANSWER = {
  total_ibu: 38.8,
  hop_contributions: [
    {
      name: 'Magnum',
      time_min: 60,
      amount_g: 28,
      ibu: 38.8,
      utilization: 23.1,
      use: 'Whirlpool',
      form: 'Pellet',
    },
  ],
}

let bodies: Array<Record<string, unknown>>

beforeEach(() => {
  bodies = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (_url: string, init: RequestInit = {}) => {
      if (init.body) bodies.push(JSON.parse(init.body as string))
      return {
        ok: true,
        status: 200,
        json: async () => ANSWER,
      } as unknown as Response
    })
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const mountOptions = {
  global: {
    stubs: {
      Dialog: { template: '<div><slot /></div>' },
      DialogContent: { template: '<div><slot /></div>' },
      DialogHeader: { template: '<div><slot /></div>' },
      DialogTitle: { template: '<div><slot /></div>' },
      DialogDescription: { template: '<div><slot /></div>' },
      Button: {
        props: ['disabled', 'variant', 'size'],
        template: '<button :disabled="disabled"><slot /></button>',
      },
    },
  },
}

describe('HopScheduleOptimizer units', () => {
  it('asks for the batch in litres and each addition in grams', () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    const batchLabel = wrapper
      .findAll('label')
      .find((l) => l.attributes('for') === 'batch-size')
    expect(batchLabel?.text()).toBe('Batch Size (L)')
    expect(
      (wrapper.find('#batch-size').element as HTMLInputElement).value
    ).toBe('20')
  })

  it('posts batch_size_l and amount_g', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    // Add an addition, then calculate.
    await (wrapper.vm as any).addHop()
    await flushPromises()
    await (wrapper.vm as any).calculateSchedule()
    await flushPromises()

    expect(bodies).toHaveLength(1)
    const body = bodies[0] as {
      batch_size_l: number
      hops: Array<Record<string, unknown>>
    }
    expect(body.batch_size_l).toBe(20)
    expect(body.hops[0].amount_g).toBe(28)
    expect(JSON.stringify(body)).not.toContain('batch_size_gal')
    expect(JSON.stringify(body)).not.toContain('amount_oz')
  })

  it('asks when each hop goes in, as a recipe does', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)
    await (wrapper.vm as any).addHop()
    const use = wrapper.get('#hop-use-0')
    expect(use.findAll('option').map((o) => o.text())).toEqual(['Boil', 'First Wort', 'Whirlpool'])
    await use.setValue('Whirlpool')
    await (wrapper.vm as any).calculateSchedule()
    await flushPromises()
    expect(bodies[0]).toMatchObject({ hops: [{ use: 'Whirlpool', form: 'Pellet' }] })
    expect(wrapper.get('tbody').text()).toContain('Whirlpool')
  })

  it('asks nothing for a number that cannot be right, and says which (#259)', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)
    await (wrapper.vm as any).addHop()
    await wrapper.find('#hop-alpha-0').setValue(120)
    await (wrapper.vm as any).calculateSchedule()
    await flushPromises()
    expect(bodies).toHaveLength(0)
    expect(wrapper.find('[data-testid="hop-schedule-impossible"]').text()).toBe(
      'Check Alpha Acid: only 0 to 70 is possible.'
    )
    await wrapper.find('#hop-alpha-0').setValue(12)
    await (wrapper.vm as any).calculateSchedule()
    await flushPromises()
    expect(bodies).toHaveLength(1)
    expect(wrapper.find('[data-testid="hop-schedule-impossible"]').exists()).toBe(false)
  })

  it('drops the IBU as soon as a box it was counted with changes', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)
    await (wrapper.vm as any).addHop()
    for (const box of ['#hop-amount-0', '#batch-size']) {
      await (wrapper.vm as any).calculateSchedule()
      await flushPromises()
      expect(wrapper.text()).toContain('38.8 IBU')
      await wrapper.get(box).setValue(56)
      expect(wrapper.text()).not.toContain('38.8 IBU')
    }
  })

  it('names an emptied amount instead of asking the server', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)
    await (wrapper.vm as any).addHop()
    await wrapper.get('#hop-amount-0').setValue('')
    await (wrapper.vm as any).calculateSchedule()
    await flushPromises()
    expect(bodies).toHaveLength(0)
    expect(wrapper.get('[data-testid="hop-schedule-missing"]').text()).toBe('Enter Amount to get a result.')
  })

  it('shows the contribution weight in grams', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    await (wrapper.vm as any).addHop()
    await (wrapper.vm as any).calculateSchedule()
    await flushPromises()

    expect(wrapper.text()).toContain('28 g')
    expect(wrapper.text()).not.toContain(' oz')
  })

  // #542: the backend now ranks substitutes by closeness to this alpha, so
  // the dialog says so -- the Match column is no longer the sort order.
  it('asks for substitutes near the hop alpha and says they are ordered by it', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    await (wrapper.vm as any).showSubstitutions('Cascade', 5.5)
    await flushPromises()

    expect(bodies.at(-1)).toEqual({ hop_name: 'Cascade', alpha_acid: 5.5 })
    expect(wrapper.text()).toContain('closest alpha acid to 5.5% first')
  })

  it('asks without an alpha when the alpha box is empty', async () => {
    const wrapper = mount(HopScheduleOptimizer, mountOptions)

    await (wrapper.vm as any).showSubstitutions('Cascade', '')
    await flushPromises()

    expect(bodies.at(-1)).toEqual({ hop_name: 'Cascade' })
    expect(wrapper.text()).not.toContain('closest alpha acid')
  })
})
