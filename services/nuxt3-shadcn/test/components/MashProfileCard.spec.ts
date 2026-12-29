import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import FermentationProfileCard from '@/components/batch/FermentationProfileCard.vue'
import MashProfileCard from '@/components/batch/MashProfileCard.vue'

const mashProfiles = [
  { id: 1, name: 'Single Infusion' },
  { id: 2, name: 'Step Mash' },
]
const mashSteps = [
  { name: 'Saccharification', description: 'Convert starches', temperature: 67, time: 60 },
  { name: 'Mash Out', temperature: 76, time: 10 },
]

const base = {
  mashProfiles,
  mashSteps,
  totalMashTime: 70,
  loading: false,
  mashChartSteps: [],
  selectedProfileId: 1,
}

describe('BatchMashProfileCard (MashProfileCard.vue)', () => {
  it('renders steps and total mash time', () => {
    const text = mount(MashProfileCard, { props: base }).text()
    expect(text).toContain('Saccharification')
    expect(text).toContain('67°C')
    expect(text).toContain('70 min')
    expect(text).toContain('Mash Out')
  })

  it('shows a step without a time, and no total then', () => {
    const text = mount(MashProfileCard, {
      props: { ...base, totalMashTime: null, mashSteps: [mashSteps[0], { ...mashSteps[1], time: null }] },
    }).text()
    expect(text).toMatch(/Mash Out.*76°C.*no time/s)
    expect(text).toMatch(/Total:\s*—/)
  })

  it('shows the loading state', () => {
    const text = mount(MashProfileCard, {
      props: { ...base, loading: true, mashProfiles: [], mashSteps: [] },
    }).text()
    expect(text).toContain('Loading mash profiles')
  })

  it('shows the empty-profiles state', () => {
    const text = mount(MashProfileCard, {
      props: { ...base, mashProfiles: [], mashSteps: [] },
    }).text()
    expect(text).toContain('No mash profiles yet')
  })

  it.each([
    ['mash', MashProfileCard, { ...base, mashProfiles: [], mashSteps: [] }],
    ['fermentation', FermentationProfileCard, {
      fermentationProfiles: [], fermentationSteps: [], fermentationChartSteps: [], isPressurized: false,
      totalDays: 0, loading: false, selectedProfileId: null,
    }],
  ])('offers to create a %s profile, but not to a viewer (#459)', (_kind, card: any, props) => {
    const text = (readOnly: boolean) => mount(card, { props: { ...props, readOnly } }).text()
    expect(text(false)).toContain('Create')
    expect(text(true)).not.toContain('Create')
  })

  it('shows the no-selection state when there are no steps', () => {
    const text = mount(MashProfileCard, {
      props: { ...base, selectedProfileId: null, mashSteps: [] },
    }).text()
    expect(text).toContain('No mash profile selected')
  })

  it('does not say that nothing is selected when the steps of the profile are missing', () => {
    const text = mount(MashProfileCard, {
      props: { ...base, selectedProfileId: '1', mashSteps: [] },
    }).text()
    expect(text).not.toContain('No mash profile selected')
    expect(text).toContain('No steps to show')
  })

  it('emits refresh when the refresh button is clicked', async () => {
    const wrapper = mount(MashProfileCard, { props: base })
    const refreshBtn = wrapper
      .findAll('button')
      .find((b) => b.attributes('title') === 'Refresh mash profiles')
    await refreshBtn!.trigger('click')
    expect(wrapper.emitted('refresh')).toBeTruthy()
  })
})
