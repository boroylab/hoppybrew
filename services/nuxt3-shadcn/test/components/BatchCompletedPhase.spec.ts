/**
 * The complete and archived phase card (T7d).
 *
 * The card was 37 lines: "Completed phase component - placeholder for now"
 * above an Archive button. So the end of a brew -- the tasting notes, the
 * rating, the final numbers -- was the one thing the app never showed, with
 * the brewer's own tasting notes sitting unread in `brewfather_data`.
 *
 * What these tests hold down:
 *
 *  1. The tastings are here (`BatchTastings`, which has its own spec), and a
 *     batch without one says so.
 *  2. Archive is **behind a confirmation** that names the batch, and
 *     cancelling emits nothing.
 *  3. Archive is **absent**, not disabled, on a batch that is already
 *     archived -- which is also a batch the status endpoint would refuse,
 *     because `archived` is terminal.
 *  4. The record stays **editable on an archived batch**: most tasting
 *     notes are on archived batches, and opening the last bottle of an
 *     old beer is exactly when one gets written.
 */
import { beforeEach, describe, it, expect, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import BatchCompletedPhase from '@/components/batch/BatchCompletedPhase.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import type { WorkflowHistoryEntry } from '@/composables/useBatches'
import { specGlobals } from '../utils/specGlobals'
import { BOTTLE_ESTIMATE, KEG_ESTIMATE, OVERPRIMED_ESTIMATE } from '../utils/carbonationEstimates'

/** What the server answers for the carbonation; null when it cannot be asked. */
let estimate: unknown = null
beforeEach(() => {
  estimate = null
  specGlobals.fetch = vi.fn(async () => ({
    ok: estimate !== null,
    status: estimate === null ? 503 : 200,
    statusText: '',
    json: async () => estimate,
  }))
})

const stubs = {
  Card: { template: '<div><slot /></div>' },
  CardHeader: { template: '<div><slot /></div>' },
  CardTitle: { template: '<div><slot /></div>' },
  CardDescription: { template: '<div><slot /></div>' },
  CardContent: { template: '<div><slot /></div>' },
  // Radix portals its content to document.body, where `wrapper.find` cannot
  // see it. These keep the confirmation's markup inline and findable.
  AlertDialog: { template: '<div><slot /></div>' },
  AlertDialogContent: {
    template: '<div data-testid="archive-dialog"><slot /></div>',
  },
  AlertDialogHeader: { template: '<div><slot /></div>' },
  AlertDialogTitle: { template: '<h2><slot /></h2>' },
  AlertDialogDescription: { template: '<p><slot /></p>' },
  AlertDialogFooter: { template: '<div><slot /></div>' },
  // The list has its own spec; what matters here is what it is given.
  BatchTastings: {
    props: ['batchId', 'canEdit'],
    template: '<div data-testid="tastings-stub"><slot name="empty" /></div>',
  },
  // The results now include the wort card, whose volumes sheet is a dialog
  // too; it has its own spec.
  BatchBrewVolumesSheet: true,
  Icon: true,
}

const mountCard = (batch: any, history: WorkflowHistoryEntry[] = []) =>
  mount(BatchCompletedPhase, {
    props: { batch, history },
    global: { stubs },
  })

/** A `complete` batch with a tasting note and a rating of 100. */
const COMPLETE_WITH_TASTING = {
  id: 2,
  batch_name: 'Citra Pale Ale',
  status: 'complete',
  packaging_date: '2021-06-01',
  measured_abv: 5.6,
  carbonation_method: 'forced',
  taste_notes: 'People tend to say it is a bit bitter, but I like it.',
  taste_rating: 100,
}

/** A batch that finished with nothing written down about how it tasted. */
const COMPLETE_WITHOUT_TASTING = {
  id: 34,
  batch_name: 'Nameless Bitter',
  status: 'complete',
}

/** An archived batch with a note and no rating (`tasteRating: null`). */
const ARCHIVED_NOTE_ONLY = {
  id: 13,
  batch_name: 'Cloudy Wheat',
  status: 'archived',
  packaging_date: '2021-09-14',
  measured_abv: 4.8,
  carbonation_method: 'priming',
  taste_notes: 'Due to the excessive amount of yeast, the beer is cloudy.',
  taste_rating: null as number | null,
}

describe('a cider that can ferment again (#305)', () => {
  it.each(['complete', 'archived'])('keeps its warning on a batch that is %s', (status) => {
    const warning = 'Bottles must stay cold, or they can burst.'
    const wrapper = mountCard({ id: 3, status, beverage_type: 'cider', finishing: { warning, sweeteners: [] } })
    expect(wrapper.get('[data-testid="completed-refermentation-warning"]').text()).toBe(warning)
    expect(mountCard({ id: 4, status }).find('[data-testid="completed-refermentation-warning"]').exists()).toBe(false)
  })
})

describe('bottles with too much sugar in them (#365)', () => {
  const primed = { id: 5, status: 'complete', packaging_date: '2026-12-01', package_type: 'bottles', carbonation_method: 'priming' }

  it('keep their warning once the batch is complete', async () => {
    estimate = OVERPRIMED_ESTIMATE
    const wrapper = mountCard(primed)
    await flushPromises()
    expect(wrapper.get('[data-testid="completed-bottle-pressure-warning"]').text()).toContain('about 5.0 volumes')
  })

  it('and nothing is said of the right amount, or when it cannot be asked', async () => {
    for (const answer of [BOTTLE_ESTIMATE, null]) {
      estimate = answer
      const wrapper = mountCard(primed)
      await flushPromises()
      expect(wrapper.find('[data-testid="completed-bottle-pressure-warning"]').exists()).toBe(false)
    }
  })
})

describe('the carbonation on the packaging card (#368)', () => {
  const kegged = { id: 6, status: 'complete', packaging_date: '2026-12-01', package_type: 'keg', carbonation_method: 'forced', co2_volumes: 2.506 }
  const card = async (batch: any, answer: unknown) => {
    estimate = answer
    const wrapper = mountCard(batch)
    // Nothing is shown that the answer may contradict.
    expect(wrapper.find('[data-testid="packaging-achieved-co2"]').exists()).toBe(false)
    await flushPromises()
    const found = wrapper.find('[data-testid="packaging-achieved-co2"]')
    return found.exists() ? found.text() : null
  }

  it('is the Conditioning page\'s, with the readings since', async () => {
    const reading = { ...KEG_ESTIMATE, settles_at_volumes: 3.25, conditions: { ...KEG_ESTIMATE.conditions!, source: 'reading' } }
    const text = await card(kegged, reading)
    expect(text).toContain('3.25')
    expect(text).toContain('last reading')
  })

  it('is the record\'s where the estimate cannot be asked', async () => {
    expect(await card(kegged, null)).toContain('2.51')
  })

  it('is not given for bottles that can ferment again, nor made up for a gap in the record', async () => {
    const primed = { ...kegged, package_type: 'bottles', carbonation_method: 'priming' }
    expect(await card(primed, { ...BOTTLE_ESTIMATE, available: false, settles_at_volumes: null, reason: 'can_ferment_again' })).toBeNull()
    expect(await card({ ...primed, co2_volumes: null }, BOTTLE_ESTIMATE)).toBeNull()
  })
})

describe('BatchCompletedPhase (T7d)', () => {
  it('shows the record instead of a placeholder', () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    expect(wrapper.text()).not.toContain('placeholder')
    // The final numbers, through the one component that owns them.
    expect(wrapper.find('[data-testid="packaging-record"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('5.6%')
  })

  it('has the tastings of this batch, and invites the first one', () => {
    const wrapper = mountCard(COMPLETE_WITHOUT_TASTING)
    const list = wrapper.findComponent('[data-testid="tastings-stub"]') as any
    expect(list.props()).toEqual({ batchId: 34, canEdit: true })
    expect(wrapper.find('[data-testid="no-tastings"]').text()).toContain('No tasting yet')
  })

  it('lets a viewer read the tastings but not edit them', () => {
    const { user } = useCurrentUser()
    const before = user.value
    user.value = { id: 9, username: 'guest', role: 'viewer' } as any
    const list = mountCard(COMPLETE_WITH_TASTING).findComponent('[data-testid="tastings-stub"]') as any
    expect(list.props('canEdit')).toBe(false)
    user.value = before
  })

  it('lets a tasting be written on an archived batch, and passes on that one was', async () => {
    // `archived` is terminal for the status machine. That is not the same as
    // the record being frozen: the last bottle is opened years later.
    const wrapper = mountCard(ARCHIVED_NOTE_ONLY)
    const list = wrapper.findComponent('[data-testid="tastings-stub"]') as any
    expect(list.props('canEdit')).toBe(true)
    list.vm.$emit('changed')
    expect(wrapper.emitted('taste-saved')).toHaveLength(1)
  })

  // ── the confirmation ──────────────────────────────────────────────────────

  it('does not archive on one tap', async () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    await wrapper.find('[data-testid="open-archive-confirm"]').trigger('click')

    // The confirmation is up and nothing has been emitted yet.
    expect(wrapper.emitted('archive-batch')).toBeUndefined()
    expect(wrapper.find('[data-testid="archive-confirm"]').exists()).toBe(true)
  })

  it('names the batch in the confirmation', () => {
    // A confirmation that does not say what it is about is one nobody reads.
    const wrapper = mountCard(COMPLETE_WITH_TASTING)
    const dialog = wrapper.find('[data-testid="archive-dialog"]')

    expect(dialog.text()).toContain('Citra Pale Ale')
    expect(dialog.text()).toContain('no way to bring it back')
  })

  it('still names the batch when batch_name is the import placeholder', () => {
    // **Imported batches are often all called "Batch"** -- that is what a
    // Brewfather import stores. So the first version of this
    // dialog read "Batch will be archived." on almost every beer in the app,
    // in the one dialog whose whole reason to exist is making sure you
    // archive the batch you meant (found in review).
    const wrapper = mountCard({
      id: 32,
      batch_name: 'Batch',
      batch_number: 32,
      recipe: { name: 'Abbey Tripel' },
      status: 'complete',
    })

    const text = wrapper.find('[data-testid="archive-dialog-text"]').text()
    expect(text).toContain('Abbey Tripel')
    expect(text).toContain('batch #32')
    expect(text).not.toMatch(/^Batch will be archived/)
  })

  it('falls back to its own wording when nothing identifies the batch', () => {
    const wrapper = mountCard({ id: 99, status: 'complete' })

    expect(wrapper.find('[data-testid="archive-dialog-text"]').text()).toContain(
      'This batch will be archived'
    )
  })

  it('archives once the confirmation is accepted', async () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    await wrapper.find('[data-testid="open-archive-confirm"]').trigger('click')
    await wrapper.find('[data-testid="archive-confirm"]').trigger('click')

    expect(wrapper.emitted('archive-batch')).toHaveLength(1)
  })

  it('writes nothing when the confirmation is cancelled', async () => {
    const wrapper = mountCard(COMPLETE_WITH_TASTING)

    await wrapper.find('[data-testid="open-archive-confirm"]').trigger('click')
    await wrapper.find('[data-testid="archive-cancel"]').trigger('click')

    expect(wrapper.emitted('archive-batch')).toBeUndefined()
    // And the Archive button is still there, because nothing happened.
    expect(wrapper.find('[data-testid="open-archive-confirm"]').exists()).toBe(
      true
    )
  })

  // ── a finished batch is not asked to do anything ──────────────────────────

  it('offers no archive action on a batch that is already archived', () => {
    // It used to, and pressing it routed through the status endpoint and came
    // back 400: `archived` is terminal and has no transitions out of it at
    // all. T7d point 5.
    const wrapper = mountCard(ARCHIVED_NOTE_ONLY)

    expect(wrapper.find('[data-testid="open-archive-confirm"]').exists()).toBe(
      false
    )
    expect(wrapper.find('[data-testid="archived-note"]').text()).toContain(
      'cannot be moved back'
    )
  })

  it('dates the archive from the workflow history when there is a row', () => {
    const history = [
      {
        id: '1',
        batch_id: '13',
        from_status: 'complete',
        to_status: 'archived',
        changed_at: '2026-10-21T09:15:00',
      },
    ] as WorkflowHistoryEntry[]

    const wrapper = mountCard(ARCHIVED_NOTE_ONLY, history)

    expect(wrapper.find('[data-testid="archived-note"]').text()).toContain(
      '21 Oct 2026'
    )
  })

  it('says it is archived without a date when there is no history row', () => {
    // An older database's state for its archived batches: there is no
    // `-> archived` row in the table, and this task deliberately adds no column for
    // one. Nothing shown beats a date nobody recorded.
    const wrapper = mountCard(ARCHIVED_NOTE_ONLY)
    const note = wrapper.find('[data-testid="archived-note"]').text()

    expect(note).toContain('This batch is archived')
    expect(note).not.toContain('since')
  })
})

describe('Brew again (#184)', () => {
  it('is offered for a batch that was brewed, and asks the page to open it', async () => {
    const wrapper = mountCard({ id: 1, status: 'archived' })
    await wrapper.get('[data-testid="brew-again"]').trigger('click')
    expect(wrapper.emitted('brew-again')).toHaveLength(1)
  })
  it('promises a cider no mash and no brewing water', () => {
    const card = mountCard({ id: 1, status: 'complete', beverage_type: 'cider' }).get('[data-testid="brew-again-card"]')
    expect(card.text()).not.toMatch(/mash|water/)
  })
  it('is not there while the batch is only planned', () => {
    expect(mountCard({ id: 1, status: 'planning' }).find('[data-testid="brew-again-card"]').exists()).toBe(false)
  })
})
