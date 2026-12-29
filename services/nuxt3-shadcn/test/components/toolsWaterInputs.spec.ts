/**
 * The two Water Adjust pieces of the Tools page with logic of their own (#66):
 * the ion boxes, which build their ids from a prefix, and the grain bill,
 * which edits malts in place and asks the page to add or remove one. And the
 * results, which mark every figure that misses its target (#264).
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { reactive } from 'vue'
import WaterIonInputs from '@/components/tools/WaterIonInputs.vue'
import MashGristEditor from '@/components/tools/MashGristEditor.vue'
import WaterAdjustmentResults from '@/components/tools/WaterAdjustmentResults.vue'
import { computeWaterAdjustments, waterMisses } from '@/composables/waterSalts'

const profile = () =>
  reactive({
    calcium: 50,
    magnesium: 10,
    sodium: 15,
    chloride: 60,
    sulfate: 120,
    bicarbonate: 80,
  })

describe('WaterIonInputs', () => {
  it('keeps the ids and labels the page has always had', () => {
    const wrapper = mount(WaterIonInputs, {
      props: { title: 'Source Water Profile (ppm)', idPrefix: 'src', profile: profile() },
    })
    expect(wrapper.get('h3').text()).toBe('Source Water Profile (ppm)')
    const ids = wrapper.findAll('input').map((i) => i.attributes('id'))
    expect(ids).toEqual(['srcCa', 'srcMg', 'srcNa', 'srcCl', 'srcSO4', 'srcHCO3'])
    const labels = wrapper.findAll('label').map((l) => [l.attributes('for'), l.text()])
    expect(labels[4]).toEqual(['srcSO4', 'Sulfate (SO₄²⁻)'])
  })

  it('writes a typed number into the profile it was given', async () => {
    const water = profile()
    const wrapper = mount(WaterIonInputs, {
      props: { title: 'Target', idPrefix: 'tgt', profile: water },
    })
    await wrapper.get('#tgtCl').setValue('95')
    expect(water.chloride).toBe(95)
  })
})

describe('MashGristEditor', () => {
  const grist = () => reactive([{ name: 'Pilsner malt', weight_kg: 5, color: 3.5 }])

  it('edits the malt in place', async () => {
    const malts = grist()
    const wrapper = mount(MashGristEditor, { props: { grist: malts } })
    await wrapper.get('#mashMaltName0').setValue('Crystal 150')
    await wrapper.get('#mashMaltWeight0').setValue('0.4')
    expect(malts[0]).toEqual({ name: 'Crystal 150', weight_kg: 0.4, color: 3.5 })
  })

  it('asks the page to add a malt, and to remove the one clicked', async () => {
    const malts = reactive([
      { name: 'A', weight_kg: 1, color: 3 },
      { name: 'B', weight_kg: 1, color: 300 },
    ])
    const wrapper = mount(MashGristEditor, { props: { grist: malts } })
    const removes = wrapper.findAll('[data-testid="mash-malt-remove"]')
    expect(removes[1].attributes('aria-label')).toBe('Remove malt 2')
    await removes[1].trigger('click')
    await wrapper.get('[data-testid="mash-malt-add"]').trigger('click')
    expect(wrapper.emitted('remove')).toEqual([[1]])
    expect(wrapper.emitted('add')).toHaveLength(1)
  })
})

describe('WaterAdjustmentResults', () => {
  const results = (target: ReturnType<typeof profile>) => {
    const waterAdjustments = computeWaterAdjustments(profile(), target, 20)
    return mount(WaterAdjustmentResults, {
      props: {
        waterMissing: null, waterAdjustments, waterVolume: 20,
        targetMisses: waterMisses(profile(), target, waterAdjustments.finalWater),
        mashPhFigure: '-', mashPhResult: null, mashPhLoading: false, mashPhError: null, mashPhVerdict: '',
      },
      global: { stubs: { Icon: true } },
    })
  }

  it('marks a figure that misses its target and says what would help', () => {
    const wrapper = results({ ...profile(), bicarbonate: 40 })
    expect(wrapper.get('[data-testid="final-bicarbonate"]').text()).toMatch(/80.*target 40/s)
    expect(wrapper.get('[data-testid="final-calcium"]').text()).not.toContain('target')
    expect(wrapper.get('[data-testid="water-misses"]').text()).toMatch(/Bicarbonate: 80 ppm, target 40\..*acid/s)
  })

  it('shows the target of a figure that is close, without a warning', () => {
    const wrapper = results({ calcium: 100, magnesium: 15, sodium: 20, chloride: 100, sulfate: 200, bicarbonate: 80 })
    expect(wrapper.get('[data-testid="final-calcium"]').text()).toMatch(/93.*target 100/s)
    expect(wrapper.get('[data-testid="final-calcium"]').html()).not.toContain('warn')
    expect(wrapper.find('[data-testid="water-misses"]').exists()).toBe(false)
  })

  it.each([[5.73, true], [5.4, false]])('colours a mash pH of %s by whether it is in the range', async (estimated_ph, outside) => {
    const wrapper = results(profile())
    await wrapper.setProps({
      mashPhResult: { estimated_ph, uncertainty_ph: 0.15, grist_ph: 5.75, residual_alkalinity_meq_l: 0, mash_thickness_l_per_kg: 4, notes: [] } as never,
    })
    expect(wrapper.get('[data-testid="mash-ph"]').classes('text-warn')).toBe(outside)
  })

  it('has no warning when every target is reached', () => {
    const wrapper = results(profile())
    expect(wrapper.find('[data-testid="water-misses"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('do not reach')
  })

  it('has no ratio for a water without sulfate and chloride', () => {
    const none = { ...profile(), sulfate: 0, chloride: 0 }
    const wrapper = mount(WaterAdjustmentResults, {
      props: {
        waterMissing: null, waterAdjustments: computeWaterAdjustments(none, none, 20), waterVolume: 20,
        targetMisses: [], mashPhFigure: '-', mashPhResult: null, mashPhLoading: false, mashPhError: null, mashPhVerdict: '',
      },
    })
    expect(wrapper.get('[data-testid="water-ratio"]').text()).not.toMatch(/∞|Balanced|NaN/)
  })

  it('says the calcium chloride is the dry salt, when there is some', () => {
    const dry = 'Grams of the dry salt.'
    expect(results({ ...profile(), calcium: 80, chloride: 110 }).text()).toContain(dry)
    expect(results(profile()).text()).not.toContain(dry)
  })
})
