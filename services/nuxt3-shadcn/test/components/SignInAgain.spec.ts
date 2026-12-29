/** Signed out with something typed: the password is asked on top of the page. */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import SignInAgain from '@/components/SignInAgain.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { askingToSignIn, askToSignIn, signedInAgain, staysOn } from '@/lib/signInAgain'
import { specGlobals } from '../utils/specGlobals'

const ANNA = { id: 1, username: 'anna', full_name: 'Anna', role: 'brewer', is_active: true }
let wrapper: VueWrapper
let sent: string[]
let rightPassword: boolean

const button = (label: string) =>
  [...document.querySelectorAll('button')].find((one) => one.textContent?.trim() === label)!

beforeEach(async () => {
  signedInAgain()
  specGlobals.clearNuxtState?.()
  specGlobals.navigateTo = vi.fn()
  specGlobals.useRoute = vi.fn(() => ({ path: '/recipes/7', fullPath: '/recipes/7?edit=1' }))
  const { user, loaded } = useCurrentUser()
  user.value = ANNA as typeof user.value
  loaded.value = true
  sent = []
  vi.stubGlobal('fetch', vi.fn(async (url: unknown, init: RequestInit = {}) => {
    if (!String(url).includes('/auth/token')) return new Response(JSON.stringify(ANNA))
    sent.push(String(init.body))
    return new Response('{}', { status: rightPassword ? 200 : 401 })
  }))
  wrapper = mount(SignInAgain, { attachTo: document.body })
  askToSignIn()
  await flushPromises()
})

afterEach(() => {
  wrapper.unmount()
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})

const signIn = async (password: string) => {
  const box = document.querySelector<HTMLInputElement>('#sign-in-again-password')!
  box.value = password
  box.dispatchEvent(new Event('input'))
  document.querySelector('form')!.dispatchEvent(new Event('submit', { cancelable: true }))
  await flushPromises()
}

describe('SignInAgain', () => {
  it('signs the same person in and leaves the page alone', async () => {
    rightPassword = false
    await signIn('wrong')
    expect(document.querySelector('[role="alert"]')?.textContent).toBe('Invalid username or password')
    expect(askingToSignIn.value).toBe(true)

    rightPassword = true
    await signIn('right one')
    expect(sent.at(-1)).toBe('username=anna&password=right+one')
    expect(askingToSignIn.value).toBe(false)
    expect(staysOn('/recipes/7')).toBe(false)
    expect(specGlobals.navigateTo).not.toHaveBeenCalled()
  })

  it('"Not now" keeps the page', async () => {
    button('Not now').click()
    await flushPromises()
    expect(askingToSignIn.value).toBe(false)
    expect(staysOn('/recipes/7')).toBe(true)
    expect(specGlobals.navigateTo).not.toHaveBeenCalled()
  })

  it('somebody else goes to the sign-in page', async () => {
    button('Sign in as somebody else').click()
    await flushPromises()
    expect(useCurrentUser().user.value).toBeNull()
    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/login?redirect=%2Frecipes%2F7%3Fedit%3D1')
  })
})
