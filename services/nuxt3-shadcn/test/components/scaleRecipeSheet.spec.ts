/**
 * Applying a scale on the recipe page: which size brings the old amounts back
 * (#371). There is no page for a recipe's earlier versions.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'

import ScaleRecipeSheet from '@/components/recipe/ScaleRecipeSheet.vue'
import { useToast } from '@/composables/useToast'
import type { Recipe } from '@/types/recipe'

afterEach(() => {
  vi.unstubAllGlobals()
  useToast().clear()
  document.body.innerHTML = ''
})

it('names the size the recipe had, before and after it is scaled', async () => {
  const scaled = { scaled_recipe: { fermentables: [], hops: [], miscs: [], yeasts: [] }, metrics: {} }
  vi.stubGlobal('useApiConfig', () => ({ normalizePath: (p: string) => p, buildUrl: (p: string) => p, apiBaseUrl: '' }))
  vi.stubGlobal('fetch', vi.fn(async () => ({
    ok: true, status: 200, statusText: 'OK', json: async () => scaled,
  }) as unknown as Response))
  const recipe = { id: 7, name: 'Pale', batch_size: 20 } as unknown as Recipe
  const wrapper = mount(ScaleRecipeSheet, { props: { open: false, recipe }, attachTo: document.body })
  await wrapper.setProps({ open: true })
  await flushPromises()

  const find = <T extends HTMLElement>(id: string) => document.body.querySelector<T>(`[data-testid="${id}"]`)!
  find('scale-quick-50').click()
  await vi.waitFor(() => expect(find('scale-amounts')).not.toBeNull())
  expect(document.body.textContent).toContain('back to 20 L')

  find('scale-apply').click()
  await flushPromises()
  const { message } = useToast().toasts.value.at(-1)!
  expect(message).toMatch(/50 L.*20 L/)
  wrapper.unmount()
})
