import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import WaterVolumesCard from '@/components/batch/planning/WaterVolumesCard.vue'

// The Water card shows where each loss figure came from (#457), so a default
// is never read as a description of the pot.
const base = {
  note: { typed: null, saved: true, typedForL: null, sizeMissing: false },
  estimatedFinalVolume: '50.0',
  mashWater: 34.5,
  spargeWater: 36,
  totalWater: 70.5,
  mashThickness: 2.5,
  grainAbsorption: 1,
  evapRate: 10,
  trubLoss: 1,
}

describe('WaterVolumesCard: the source beside each loss figure', () => {
  it('shows measured, profile and default sources', () => {
    const wrapper = mount(WaterVolumesCard, {
      props: {
        ...base,
        sources: {
          grainAbsorption: { label: 'measured over 1 brew' },
          evapRate: { label: 'default' },
          trubLoss: { label: 'from profile' },
        },
      },
    })

    expect(wrapper.find('[data-testid="loss-source-grain-absorption"]').text()).toBe(
      'measured over 1 brew'
    )
    expect(wrapper.find('[data-testid="loss-source-evap-rate"]').text()).toBe('default')
    expect(wrapper.find('[data-testid="loss-source-trub-loss"]').text()).toBe('from profile')
  })

  it('has a line for what stays in the mash tun, or says it is measured along (#310)', () => {
    const card = (mashTunLoss: { litres: number; measured: boolean }) =>
      mount(WaterVolumesCard, { props: { ...base, sources: { grainAbsorption: { label: 'x' }, mashTunLoss } } })
    const added = card({ litres: 2.5, measured: false })
    expect(added.get('[data-testid="mash-tun-loss"]').text().replace(/\s+/g, ' ')).toMatch(/^Left in the mash tun.*2\.5 ?L$/)
    expect(added.find('[data-testid="mash-tun-loss-measured"]').exists()).toBe(false)
    const measured = card({ litres: 0, measured: true })
    expect(measured.find('[data-testid="mash-tun-loss"]').exists()).toBe(false)
    expect(measured.get('[data-testid="mash-tun-loss-measured"]').text()).toBe('with what stays in the mash tun')
  })

  it('shows no source line when none is given', () => {
    const wrapper = mount(WaterVolumesCard, { props: base })

    expect(wrapper.find('[data-testid="loss-source-evap-rate"]').exists()).toBe(false)
  })
})

describe('WaterVolumesCard: whose the figures are (#280)', () => {
  const card = (note: Record<string, unknown> = {}, props: Record<string, unknown> = {}) =>
    mount(WaterVolumesCard, { props: { ...base, note: { ...base.note, ...note }, ...props } })
  const said = (wrapper: ReturnType<typeof card>) => wrapper.get('[data-testid="water-note"]').text()

  it('says worked out, yours, and not saved', () => {
    expect(said(card())).toContain('Worked out from the grain')
    expect(said(card({ typed: 'litres' }))).toContain('saved with the batch')
    expect(said(card({ typed: 'losses', saved: false }))).toBe('Your figures are not saved yet.')
    expect(said(card({ typed: 'litres', typedForL: 20 }))).toContain('for 20 L')
  })

  it('has a dash and says why without a batch size', () => {
    const wrapper = card({ sizeMissing: true }, { spargeWater: null, totalWater: null, estimatedFinalVolume: null })
    expect(said(wrapper)).toContain('no size yet')
    expect(wrapper.text()).toMatch(/Final in Fermenter:\s*—/)
  })

  it('says that an hour of boil is counted for a recipe without a boil time', () => {
    expect(said(card())).not.toContain('boil time')
    expect(said(card({}, { boilAssumed: true }))).toContain('The recipe has no boil time, so 60 min is counted.')
  })

  it('saves when a changed box is left, and offers Reset for figures of your own', async () => {
    const wrapper = card()
    const box = wrapper.findAll('input')[0]
    // As the browser does: input for every key, change when the box is left.
    ;(box.element as HTMLInputElement).value = '30'
    await box.trigger('input')
    expect(wrapper.emitted('update:mashWater')).toEqual([[30]])
    expect(wrapper.emitted('commit')).toBeUndefined()
    await box.trigger('change')
    expect(wrapper.emitted('commit')).toHaveLength(1)
    const reset = (w: typeof wrapper) => w.findAll('button').find((b) => b.text().includes('Reset'))
    expect(reset(wrapper)).toBeUndefined()
    const mine = card({ typed: 'losses' })
    await reset(mine)!.trigger('click')
    expect(mine.emitted('reset')).toHaveLength(1)
  })

  it('has nothing to change for a viewer', () => {
    const wrapper = card({ typed: 'litres' }, { readOnly: true })
    expect(wrapper.findAll('input').every((box) => box.attributes('disabled') !== undefined)).toBe(true)
    expect(wrapper.text()).not.toContain('Reset')
  })
})
