/**
 * A viewer on the brew day and the plan (#309): everything is there to look at,
 * and nothing can be ticked, started or typed. The page used to count a timer
 * that nobody had saved.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import BatchBrewingPhase from '@/components/batch/BatchBrewingPhase.vue'
import BatchHeader from '@/components/batch/BatchHeader.vue'
import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import BatchInfoCard from '@/components/batch/planning/BatchInfoCard.vue'
import PlanningPhaseHeader from '@/components/batch/planning/PlanningPhaseHeader.vue'
import type { BatchStatus } from '@/composables/useBatches'
import { asBatch } from '../utils/batchFixture'
import { specGlobals } from '../utils/specGlobals'

const signIn = (role: string | null) => {
  useState<unknown>('current-user', () => null).value = role ? { id: 1, username: 'u', role, full_name: 'U' } : null
  useState<boolean>('current-user-loaded', () => false).value = true
}

let wrapper: VueWrapper
beforeEach(() => {
  specGlobals.clearNuxtState?.()
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, statusText: 'OK', json: async (): Promise<unknown[]> => [] })))
})
afterEach(() => {
  wrapper?.unmount()
  vi.unstubAllGlobals()
})

describe('the guided brew day', () => {
  const LABELS = ['Initialization', 'Mashing', 'Boil', 'Chilling', 'Cleaning']
  async function openAll(role: string | null) {
    signIn(role)
    wrapper = mount(BrewDayWorkflow, {
      attachTo: document.body,
      props: {
        batch: {
          id: 1, batch_name: 'One', recipe: { boil_time: 60 },
          inventory_hops: [{ id: 11, name: 'Magnum', amount: 38, use: 'Boil', time: 60 }],
          brew_day_state: { brewStartedAt: '2026-12-26T08:00:00Z' },
        },
      },
      global: { stubs: { Icon: true, BatchProfileTemperatureChart: true } },
    })
    await flushPromises()
    for (const label of LABELS) {
      const head = wrapper.findAll('button').find((b) => b.classes('w-full') && b.text().startsWith(label))!
      if (!head.find('.rotate-180').exists()) await head.trigger('click')
    }
  }
  /** What can be pressed or typed in, but for the five headings. */
  const live = () =>
    wrapper.findAll('input, select, textarea, button').filter((c) => !c.element.matches(':disabled') && !c.classes('w-full'))

  it('has nothing to press or fill in for a viewer', async () => {
    await openAll('viewer')
    expect(wrapper.findAll('input[type="checkbox"]').length).toBeGreaterThan(5)
    expect(live().map((c) => c.html())).toEqual([])
  })

  // With sign-in switched off nobody is known, and everybody may write.
  it.each(['brewer', null])('is as it was for %s', async (role) => {
    await openAll(role)
    expect(live().length).toBeGreaterThan(10)
    expect(wrapper.find('fieldset').exists()).toBe(false)
  })
})

describe('the rest of the brew day', () => {
  it.each([['viewer', false], ['brewer', true]])('for a %s: changes offered %s', async (role, offered) => {
    signIn(role)
    wrapper = mount(BatchBrewingPhase, {
      props: { batch: { id: 12, batch_name: 'One', status: 'brewing' } },
      global: { stubs: { BatchBrewDayWorkflow: true, Icon: true } },
    })
    await flushPromises()
    for (const id of ['start-fermentation', 'notes-add', 'brew-log-quick-note', 'brew-log-quick-note-save']) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists(), id).toBe(offered)
    }
  })
})

describe('the plan', () => {
  const header = (status: BatchStatus, readOnly: boolean) =>
    (wrapper = mount(PlanningPhaseHeader, { props: { status, readOnly }, global: { stubs: { Icon: true } } }))

  it('has no button back to itself', () => {
    expect(header('planning', true).findAll('button')).toHaveLength(0)
  })

  it('has the way back to the phase the batch is in, and does not speak of changes', () => {
    expect(header('fermenting', true).get('button').text()).toContain('Back to Fermentation')
    expect(wrapper.text()).not.toContain('saved')
  })

  it.each([true, false])('name, number and brewer, looking only: %s', (readOnly) => {
    wrapper = mount(BatchInfoCard, {
      props: { batchName: 'One', batchNumber: 1, brewer: 'Sam', targetBatchSize: 20, scaleFactor: 1, recipeName: 'R', readOnly } as never,
      global: { stubs: { Icon: true, NuxtLink: true } },
    })
    for (const id of ['batch_name', 'batch_number', 'brewer']) {
      expect((wrapper.get(`#${id}`).element as HTMLInputElement).disabled, id).toBe(readOnly)
    }
  })
})

describe('the menu of the batch', () => {
  const pass = { template: '<div><slot /></div>' }
  it.each([['viewer', false], ['brewer', true], [null, true]])('for %s: Edit Batch Details %s', async (role, offered) => {
    signIn(role)
    wrapper = mount(BatchHeader, {
      props: { batch: asBatch({ id: 7, batch_name: 'One', status: 'planning' }), currentPhase: 'planning' },
      global: {
        stubs: {
          DropdownMenu: pass, DropdownMenuTrigger: pass, DropdownMenuContent: pass, DropdownMenuLabel: pass,
          DropdownMenuSeparator: true, DropdownMenuItem: pass, OwnerBadge: true, OwnerReassign: true,
        },
      },
    })
    await flushPromises()
    expect(wrapper.text().includes('Edit Batch Details')).toBe(offered)
    expect(wrapper.text()).toContain('Schedule')
  })
})
