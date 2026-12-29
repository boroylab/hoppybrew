/**
 * The sheets of a batch page that was left open while another device saved
 * (#235): what the brewer did not touch is not written back, and a figure both
 * changed is shown before it is replaced.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, h, ref, type Component } from 'vue'
import BatchBrewVolumesSheet from '@/components/batch/BatchBrewVolumesSheet.vue'
import BatchCarbonationGuide from '@/components/batch/BatchCarbonationGuide.vue'
import BatchConditioningSheet from '@/components/batch/BatchConditioningSheet.vue'
import BatchPackagingSheet from '@/components/batch/BatchPackagingSheet.vue'
import { useBatches, type Batch } from '@/composables/useBatches'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useToast } from '@/composables/useToast'
import { batchServer } from '../utils/batchServer'
import { specGlobals } from '../utils/specGlobals'

const KEG = { label: null as string | null, size_l: 19, volume_l: 19 }
let server: ReturnType<typeof batchServer>
let page: VueWrapper | null = null
const open = ref(true)

/** The page: loaded some time ago, and handing the shared batch to its sheet. */
async function openPage(sheet: Component, loaded: object = server.batch) {
  const { currentBatch } = useBatches()
  currentBatch.value = structuredClone(loaded) as Batch
  open.value = true
  page = mount(
    defineComponent(() => () => h(sheet, {
      open: open.value,
      batch: currentBatch.value,
      'onUpdate:open': (value: boolean) => (open.value = value),
    })),
    {
      global: {
        stubs: {
          ...Object.fromEntries(
            ['', 'Content', 'Header', 'Title', 'Description', 'Footer'].map((part) => [
              `AlertDialog${part}`, { template: '<div><slot /></div>' },
            ])
          ),
          Icon: true,
        },
      },
    }
  )
  await flushPromises()
}
const box = (selector: string) => page!.get<HTMLInputElement>(selector)
async function press(text: RegExp) {
  await page!.findAll('button').find((button) => text.test(button.text()))!.trigger('click')
  await flushPromises()
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: { info: vi.fn() } }))
  useToast().clear()
  server = batchServer({
    id: 11,
    status: 'conditioning',
    packaging_date: '2026-12-20',
    package_type: 'keg',
    packaged_volume_l: 19,
    kegs: [{ id: 1, position: 1, ...KEG }],
    carbonation_method: 'forced',
    measured_og: 1.05,
    measured_fg: null,
    conditioning_temp_c: 4,
    conditioning_notes: 'Cold',
  })
  specGlobals.fetch = vi.fn(server.fetch)
})
afterEach(() => {
  page?.unmount()
  page = null
  useCurrentUser().user.value = null
  vi.restoreAllMocks()
})

describe('packaging', () => {
  const save = () => press(/^Save|^Record/)

  it('looks for newer figures when it opens on an old page', async () => {
    const old = structuredClone(server.batch)
    server.elsewhere({ measured_og: 1.052 })
    await openPage(BatchPackagingSheet, old)
    expect(box('#pkg-og').element.value).toBe('1.052')
  })

  it('keeps gravities and kegs another device recorded while the sheet was open', async () => {
    await openPage(BatchPackagingSheet)
    server.elsewhere({ measured_og: 1.052, kegs: [KEG, KEG], packaged_volume_l: 38 })
    await box('#pkg-fg').setValue('1.012')
    await save()
    expect(open.value).toBe(false)
    expect(server.batch).toMatchObject({ measured_og: 1.052, measured_fg: 1.012, packaged_volume_l: 38 })
    expect(server.batch.kegs).toHaveLength(2)
  })

  it('shows the newer figure before it is replaced', async () => {
    await openPage(BatchPackagingSheet)
    server.elsewhere({ measured_fg: 1.01, measured_og: 1.052 })
    await box('#pkg-fg').setValue('1.012')
    await save()

    // Nothing was written; what was typed is still there, the rest is new.
    expect(open.value).toBe(true)
    expect(server.batch.measured_fg).toBe(1.01)
    expect(page!.text()).toContain('Changed on another device after you opened this: Measured FG 1.01.')
    expect(box('#pkg-fg').element.value).toBe('1.012')
    expect(box('#pkg-og').element.value).toBe('1.052')

    await save()
    expect(open.value).toBe(false)
    expect(server.batch).toMatchObject({ measured_fg: 1.012, measured_og: 1.052 })
  })

  it('does not drop a list of kegs that both changed', async () => {
    await openPage(BatchPackagingSheet)
    server.elsewhere({ kegs: [KEG, KEG], packaged_volume_l: 38 })
    await box('#pkg-keg-volume-0').setValue('12')
    await save()
    expect(server.batch.kegs).toHaveLength(2)
    expect(page!.text()).toContain('Kegs 2 × 19 L')
    await save()
    expect(server.batch.kegs).toEqual([{ ...KEG, volume_l: 12 }])
    expect(server.batch.packaged_volume_l).toBe(12)
  })
})

it('volumes: sends the changed box only, and asks before it replaces a newer one', async () => {
  await openPage(BatchBrewVolumesSheet)
  server.elsewhere({ pre_boil_volume_l: 30, post_boil_volume_l: 25 })
  await box('#vol-pre_boil_volume_l').setValue('29')
  await press(/^Save/)
  expect(server.saves).toEqual([{ pre_boil_volume_l: 29, base: { pre_boil_volume_l: null } }])
  expect(server.batch).toMatchObject({ pre_boil_volume_l: 30, post_boil_volume_l: 25 })
  expect(page!.get('[data-testid="volumes-error"]').text()).toContain('Pre-boil volume 30 L')
  expect(box('#vol-post_boil_volume_l').element.value).toBe('25')

  await press(/^Save/)
  expect(open.value).toBe(false)
  expect(server.batch).toMatchObject({ pre_boil_volume_l: 29, post_boil_volume_l: 25 })
})

it('conditioning: an old page does not put old notes back', async () => {
  await openPage(BatchConditioningSheet)
  server.elsewhere({ conditioning_notes: 'Clear by now' })
  await box('#cond-temp').setValue('6')
  await press(/^Save/)
  expect(open.value).toBe(false)
  expect(server.batch).toMatchObject({ conditioning_temp_c: 6, conditioning_notes: 'Clear by now' })
})

it('carbonation guide: keeps a target saved elsewhere, and says so when both set one', async () => {
  await openPage(BatchCarbonationGuide)
  useCurrentUser().user.value = { id: 1, role: 'admin' } as never
  server.elsewhere({ target_co2_volumes: 2.7 })
  await box('#guide-volumes').setValue('2.4')
  await press(/^Save/)
  expect(server.batch.target_co2_volumes).toBe(2.7)
  expect(page!.get('[data-testid="guide-save-error"]').text()).toContain('2.7')
  await press(/^Save/)
  expect(server.batch.target_co2_volumes).toBe(2.4)
})
