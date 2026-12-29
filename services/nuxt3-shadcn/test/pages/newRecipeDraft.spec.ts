/**
 * A new recipe is still there after the phone closed the app (#324).
 *
 * Closing is a page that is never unmounted: a second one is mounted beside
 * it. Leaving the page is an unmount.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import NewRecipe from '@/pages/recipes/newRecipe.vue'
import { specGlobals } from '../utils/specGlobals'

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: '/', params: {}, query: {} }),
}))

const KEY = 'hoppybrew.new-recipe.draft.v1'
const mounted: VueWrapper[] = []

function signIn(id: number | null) {
  specGlobals.useState<{ id: number } | null>('current-user', () => null).value = id === null ? null : { id }
}
async function open() {
  const wrapper = mount(NewRecipe, {
    global: {
      stubs: {
        Loading: true,
        Button: { props: ['disabled'], template: '<button :disabled="disabled"><slot /></button>' },
        NuxtLink: { template: '<a><slot /></a>' },
      },
    },
  })
  mounted.push(wrapper)
  await flushPromises()
  return wrapper
}
const nameIn = (wrapper: VueWrapper) => (wrapper.find('input#name').element as HTMLInputElement).value
const notice = (wrapper: VueWrapper) => wrapper.find('[data-testid="new-recipe-came-back"]')

beforeEach(() => {
  localStorage.clear()
  signIn(1)
  specGlobals.useApiConfig = vi.fn(() => ({ apiBaseUrl: '/api', normalizePath: (p: string) => p }))
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, statusText: 'OK', json: async () => [] })))
})
afterEach(() => {
  mounted.splice(0).forEach((wrapper) => wrapper.unmount())
  vi.unstubAllGlobals()
  signIn(null)
})

describe('a new recipe that was not saved', () => {
  it('comes back after the app was closed, with its drink, and says so', async () => {
    const before = await open()
    expect(notice(before).exists()).toBe(false)
    await before.findAll('[role="radio"]').find((choice) => /cider/i.test(choice.text()))!.trigger('click')
    await before.find('input#name').setValue('Autumn')
    await before.find('input#batch_size').setValue('12.5')

    const after = await open()
    expect(nameIn(after)).toBe('Autumn')
    expect((after.find('input#batch_size').element as HTMLInputElement).value).toBe('12.5')
    expect(after.find('[role="radio"][aria-checked="true"]').text()).toMatch(/cider/i)
    expect(notice(after).text()).toContain('This is the recipe you had not saved yet.')
  })

  it('can be emptied, and then stays away', async () => {
    await (await open()).find('input#name').setValue('Autumn')
    const after = await open()
    await notice(after).find('button').trigger('click')
    await flushPromises()

    expect(nameIn(after)).toBe('')
    expect(notice(after).exists()).toBe(false)
    expect(localStorage.getItem(KEY)).toBeNull()
  })

  it('is gone when the page was left', async () => {
    const before = await open()
    await before.find('input#name').setValue('Autumn')
    expect(localStorage.getItem(KEY)).not.toBeNull()
    before.unmount()
    mounted.pop()

    expect(localStorage.getItem(KEY)).toBeNull()
  })

  it('is only shown to the account that typed it', async () => {
    await (await open()).find('input#name').setValue('Autumn')
    signIn(2)

    expect(nameIn(await open())).toBe('')
  })

  it('does not stop the page when the storage holds something else', async () => {
    localStorage.setItem(KEY, '{"owner":1,"boxes":{"name":{"a":1},"nonsense":"x"}}')
    expect(nameIn(await open())).toBe('')
    localStorage.setItem(KEY, 'not json')
    expect(nameIn(await open())).toBe('')
  })
})
