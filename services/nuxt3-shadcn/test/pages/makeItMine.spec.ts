/** Make it mine: the page, from the plan to the saved version. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { ref } from 'vue'
import { NOW, examplePlan } from '../fixtures/makeItMine'
import { specGlobals } from '../utils/specGlobals'

const error = vi.hoisted(() => vi.fn())
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ error }) }))
vi.mock('@/composables/useEquipment', () => ({ useEquipment: () => ({ listEquipment: async () => [{ id: 3, name: 'Big pot' }] }) }))

const chat = { enabled: ref(false), draft: ref(''), open: ref(false), newChat: vi.fn() }
vi.mock('@/composables/useAiChat', () => ({ useAiChat: () => chat, useAiPage: () => {} }))

const FIGURES = { og: 1.062, fg: 1.012, abv: 6.6, ibu: 24, srm: 18 }
/** 20 L of lager at 1.050 with liquid yeast: `calculate_yeast_starter`. */
const LAGER_PITCH = { cells_needed_billions: 371.6, packages: 4, starter_size_ml: 2717, dry_yeast_g: null, package_g: null, gravity_plato: 12.39 }
const push = vi.fn()
const readOnly = ref(false)
let plan: ReturnType<typeof examplePlan>
let refusal: string | null
let sent: { url: string; body: any }[]
let wrapper: VueWrapper<any>

const settle = async () => {
  await flushPromises()
  await vi.advanceTimersByTimeAsync(400)
  await flushPromises()
}
async function open() {
  const { default: Page } = await import('@/pages/recipes/[id]/make-it-mine.vue')
  wrapper = mount(Page, {
    attachTo: document.body,
    global: { stubs: { Icon: true, BeerGlass: true, FlavourComparison: { props: ['original', 'yours'], template: '<div data-testid="comparison" />' }, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
  })
  await settle()
}
const by = (id: string) => wrapper.get(`[data-testid="${id}"]`)
const button = (text: string, within: any = wrapper) => within.findAll('button').find((one: any) => one.text().includes(text))!

const TYPED = { og: 1.05, fg: 1.012, ibu: 31, est_color: 18, est_og: 1.062 }

beforeEach(() => {
  vi.useFakeTimers({ now: NOW })
  localStorage.clear()
  specGlobals.clearNuxtState?.()
  plan = examplePlan()
  refusal = null
  sent = []
  readOnly.value = false
  chat.enabled.value = false
  vi.clearAllMocks()
  specGlobals.definePageMeta = vi.fn()
  specGlobals.useHead = vi.fn()
  vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
  vi.stubGlobal('useRouter', () => ({ push }))
  vi.stubGlobal('useCurrentUser', () => ({ loaded: ref(true), readOnly, load: vi.fn() }))
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const answer = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    if (init.method !== 'POST') return url.includes('make-it-mine') && !refusal ? answer(plan) : url.includes('make-it-mine') ? answer({ detail: refusal }, 409) : answer({})
    sent.push({ url, body: JSON.parse(String(init.body)) })
    if (url.endsWith('/calculators/yeast-starter')) return answer(LAGER_PITCH)
    if (url.endsWith('/figures')) return answer({ original: FIGURES, yours: { ...FIGURES, ibu: 26 } })
    return refusal ? answer({ detail: refusal }, 409) : answer({ recipe: { ...plan.recipe, id: 12, name: 'My Example Dark Ale' }, shopping_rows: 7 }, 201)
  }))
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('Make it mine', () => {
  it('starts from the original size and the shops that can be compared', async () => {
    await open()
    expect(by('mine-figures').text()).toMatch(/IBU26was 24/)
    // The recipe states none of its figures.
    expect(wrapper.find('[data-testid="mine-stated"]').exists()).toBe(false)
    expect((by('litres').element as HTMLInputElement).value).toBe('20')
    expect(by('need-f1').text()).toContain('buy 4 × 1 kg at Example Homebrew Shop')
    expect(by('need-f3').text()).toContain('Supermarket')
    // No delivery price: left out, and said why.
    expect((by('shop-3').get('input').element as HTMLInputElement).checked).toBe(false)
    expect(by('shop-3').text()).toContain('Its delivery prices are not entered')
    expect(wrapper.findAll('[data-testid^="way-"]').map((way) => way.get('span').text())).toEqual(['Closest to the original', 'One shop'])
  })

  it('links only to web pages', async () => {
    plan = JSON.parse(JSON.stringify(plan).replaceAll('"url":"https://', '"url":"data:text/plain,'))
    expect(JSON.stringify(plan)).toContain('"url":"data:')
    await open()
    expect(wrapper.html()).not.toContain('data:text')
  })

  it("says where the recipe's own page shows another figure (#254)", async () => {
    Object.assign(plan.recipe, TYPED)
    await open()
    // FG and colour are what the ingredients give.
    expect(by('mine-stated').text()).toContain('The recipe says OG 1.050, IBU 31, as typed or imported.')
    expect(by('mine-figures').text()).toContain('was 1.062')
  })

  it('follows another size, another way to buy and a typed number of packs', async () => {
    await open()
    await by('litres').setValue('40')
    await settle()
    expect(by('need-f1').text()).toContain('8 kg')
    expect(sent.at(-1)!.body).toMatchObject({ batch_size: 40 })

    await by('way-one').trigger('click')
    expect(by('need-f2').text()).toContain('Dark caramel malt')
    expect(by('need-f2').text()).toContain('Less raisin.')
    expect(wrapper.text()).toContain('Dark caramel malt is 7% of the malt.')

    const packs = wrapper.get('[aria-label="How many of Pilsner 1 kg"]')
    await packs.setValue('10')
    expect(by('parcel-1').text()).toContain('10 × 1 kg')
  })

  it('takes from the shelf only when asked, and gives it back', async () => {
    await open()
    expect(by('need-f1').text()).not.toContain('from your shelf')
    await by('use-shelf').trigger('click')
    expect(by('need-f1').text()).toMatch(/1.5 kg from your shelf · buy 3 × 1 kg/)
    await button('Buy it all', by('need-f1')).trigger('click')
    expect(by('need-f1').text()).toContain('buy 4 × 1 kg')
  })

  it('takes another ingredient and another amount, which keeps its share when the size changes', async () => {
    await open()
    const need = by('need-f2')
    await need.get('[aria-label="Change Special B"]').trigger('click')
    await need.get('select').setValue('caramel-dark')
    expect(need.text()).toContain('Close')
    await need.get('input').setValue('0,5')
    expect(need.text()).toContain('500 g')
    await button('50').trigger('click')
    expect(by('need-f2').text()).toContain('1.25 kg')
  })

  it('saves it under its own name with the shopping list, and plans the brew', async () => {
    await open()
    expect((by('mine-name').element as HTMLInputElement).value).toBe('My Example Dark Ale')
    await wrapper.get('form').trigger('submit')
    await settle()
    const { url, body } = sent.at(-1)!
    expect(url).toMatch(/\/recipes\/7\/make-it-mine$/)
    expect(body).toMatchObject({ name: 'My Example Dark Ale', batch_size: 20, equipment_id: null })
    expect(body.shopping.map((row: any) => row.category)).toContain('shipping')
    expect(by('mine-saved').text()).toContain('7 lines went on your shopping list. Nothing is ordered yet.')

    // The new-batch form, as from any recipe: it finds the next number (#199).
    expect(by('plan-brew').attributes('href')).toBe('/batches/newBatch?recipe=12')
  })

  it('works the figures out for the equipment it is saved with', async () => {
    // The recipe has no efficiency, so the equipment's counts.
    Object.assign(plan.recipe, { equipment_id: 3, efficiency: null })
    await open()
    const figures = () => sent.findLast(({ url }) => url.endsWith('/figures'))!.body.equipment_id
    expect(figures()).toBe(3)
    await wrapper.get('form option').setValue()
    await settle()
    expect(figures()).toBeNull()
  })

  it('says why it cannot be done, and what a refused save said', async () => {
    refusal = 'Only a beer can be made yours.'
    await open()
    expect(by('make-it-mine-error').text()).toContain('Only a beer can be made yours.')
    refusal = null
    await button('Try again').trigger('click')
    await settle()
    refusal = 'You have a recipe with this name already.'
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(wrapper.get('[role="alert"]').text()).toBe('You have a recipe with this name already.')
    expect(wrapper.find('[data-testid="mine-saved"]').exists()).toBe(false)
  })

  it('does not say that no shop has what it could not look for, or what is sold out', async () => {
    Object.assign(plan.groups['fermentable:special-b'], { known: false, offers: [] })
    Object.assign(plan.needs[1], { sure: false, options: plan.needs[1].options.slice(0, 1) })
    plan.groups['hop:magnum'].offers[0].in_stock = false
    await open()
    expect(by('need-f2').text()).toContain('Not looked for')
    expect(by('need-f2').text()).toContain('HoppyBrew does not know this one, so it cannot look for it.')
    expect(by('need-h1').text()).toContain('Sold out at Example Homebrew Shop.')
    expect(by('missing').text()).toContain('Not bought: Special B, Magnum.')
    expect(wrapper.text()).not.toContain('Not in your shops')
  })

  it('offers the AI only where there is one, and writes the question without sending it', async () => {
    await open()
    expect(wrapper.find('[data-testid="ask-ai"]').exists()).toBe(false)
    chat.enabled.value = true
    await flushPromises()
    await by('ask-ai').trigger('click')
    expect(chat.newChat).toHaveBeenCalledOnce()
    expect(chat.draft.value).toContain('to 20 litres with what I can buy')
    expect(chat.open.value).toBe(true)
  })

  it('has nothing to save with for a viewer, and a way in without shops', async () => {
    readOnly.value = true
    plan.shops = []
    for (const group of Object.values(plan.groups)) group.offers = []
    await open()
    expect(by('no-shops').text()).toContain('No shop in your catalogue sells any of this yet.')
    expect(wrapper.find('[data-testid="mine-save"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Your account can look but not save.')
  })

  it('offers the shelf only for what it can count', async () => {
    // Acidulated malt for lactic acid: nobody can say how much, so a click did nothing.
    Object.assign(plan.recipe, { miscs: [{ id: 9, name: 'Lactic acid', amount: 6.5, unit: 'ml', use: 'Mash' }] })
    const acid = { ...plan.groups['fermentable:sugar'], kind: 'misc' as const, key: 'acid', name: 'Lactic acid', unit: 'ml', grocery: false }
    plan.groups['misc:acid'] = acid
    plan.groups['misc:sour'] = { ...acid, key: 'sour', name: 'Acidulated malt', unit: 'g', stock: [{ stock_item_id: 71, name: 'Sour', amount: 900, unit: 'g', best_before: null }] }
    plan.needs.push({
      id: 'm1', kind: 'misc', name: 'Lactic acid', sure: true, lines: [9],
      options: [
        { id: 'same', fit: 'same', note: null, parts: [{ group: 'misc:acid', factor: 1 }] },
        { id: 'sour', fit: 'makeshift', note: null, parts: [{ group: 'misc:sour', factor: null }] },
      ],
    })
    await open()
    expect(by('need-m1').find('[data-testid="use-mine"]').exists()).toBe(false)
    expect(by('need-f1').find('[data-testid="use-mine"]').exists()).toBe(true)
  })

  it('asks whether a yeast is dry or liquid when the shop does not say (#386)', async () => {
    Object.assign(plan.groups['yeast:abbey'].offers[0], { pack: 11.5, form_unknown: true })
    await open()
    expect(by('yeast-form').text()).toContain('It is counted as a dry sachet.')
    // 0.534 g a litre is 10.7 g; 0.0929 packs a litre is 1.86.
    expect(by('need-y1').text()).toContain('11 g · buy 1 × 11.5 g')

    await button('Count it as liquid', by('yeast-form')).trigger('click')
    await settle()
    expect(by('need-y1').text()).toContain('buy 2 packs')
    expect(by('yeast-form').text()).toContain('It is counted as liquid.')
    expect(sent.findLast(({ url }) => url.endsWith('/figures'))!.body.yeasts[0]).toMatchObject({ form: 'Liquid', amount: 2 })

    await button('Count it as dry', by('yeast-form')).trigger('click')
    await settle()
    expect(by('need-y1').text()).toContain('buy 1 × 11.5 g')
  })

  it('says liquid yeast in packs, or one pack and a starter (#299)', async () => {
    Object.assign(plan.recipe.yeasts![0], { form: 'Liquid', type: 'Lager', amount: 1 })
    plan.groups['yeast:abbey'].offers = []
    await open()

    const yeast = by('need-y1')
    expect(yeast.text()).toContain('4 packs · or 1 pack and a starter of 2.7 L')
    expect(sent.find(({ url }) => url.endsWith('yeast-starter'))?.body).toMatchObject({ og: 1.05, volume_l: 20, pitch_rate: 1.5, yeast_form: 'liquid' })

    // The brewer takes the starter.
    await button('Change', yeast).trigger('click')
    const box = yeast.get('input')
    ;(box.element as HTMLInputElement).value = '1'
    await box.trigger('change')
    await settle()
    expect(by('need-y1').text()).toContain('1 pack · with a starter of 2.7 L')
  })
})
