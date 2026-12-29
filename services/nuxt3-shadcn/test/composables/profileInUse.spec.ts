/** What the question before a profile is deleted says about its batches (#245). */
import { describe, expect, it, vi } from 'vitest'
import { batchesOnProfile, fermentationPlanInUse, profileInUse, profileInUseText } from '@/composables/profileInUse'
import { useApi } from '@/composables/useApi'
import type { Batch } from '@/composables/useBatches'

vi.mock('@/composables/useApi', () => ({ useApi: vi.fn() }))

const batch = (id: number, fields: Partial<Batch>) =>
  ({ id, batch_name: `Brew ${id}`, batch_number: id, status: 'complete', ...fields }) as unknown as Batch

describe('the batches on a profile', () => {
  const batches = [
    batch(1, { fermentation_profile_id: 4 }),
    batch(2, { fermentation_profile_id: 4, status: 'fermenting' }),
    batch(3, { mash_profile_id: 4 }),
    batch(4, { fermentation_profile_id: 4 }),
    batch(5, { equipment_id: 4, source_water_profile_id: 4 }),
  ]
  const ids = (kind: Parameters<typeof batchesOnProfile>[1]) =>
    batchesOnProfile(batches, kind, '4').map((b) => Number(b.id))

  it('finds them by the profile they use, the ones still going first', () => {
    expect(ids('fermentation')).toEqual([2, 4, 1])
    expect(ids('mash')).toEqual([3])
    expect(ids('equipment')).toEqual([5])
    expect(ids('water')).toEqual([5])
  })

  it('says nothing for a profile no batch uses, and counts what it does not name', () => {
    expect(profileInUseText([])).toBe('')
    expect(profileInUseText(batchesOnProfile(batches, 'fermentation', 4))).toContain('Brew 2 (batch #2), Brew 4')
    const many = Array.from({ length: 9 }, (_, i) => batch(i + 1, {}))
    expect(profileInUseText(many)).toMatch(/Brew 6 \(batch #6\) and 3 more\.$/)
  })

  it('names the batches a changed plan reaches, and the ones that keep theirs (#359)', async () => {
    const batches = [
      batch(1, { fermentation_profile_id: 4 }),
      batch(2, { fermentation_profile_id: 4, status: 'fermenting' }),
      batch(3, { fermentation_profile_id: 4, status: 'planning' }),
      batch(5, { fermentation_profile_id: 4, status: 'brewing' }),
      batch(6, { fermentation_profile_id: 4, status: 'brewing', fermentation_started_at: '2026-12-20T10:00:00Z' }),
      batch(7, { fermentation_profile_id: 8 }),
    ]
    const get = vi.fn(async () => ({ data: { value: batches }, error: { value: null } }))
    vi.mocked(useApi).mockReturnValue({ get } as unknown as ReturnType<typeof useApi>)
    const text = await fermentationPlanInUse(4)
    expect(text).toContain('have not started yet: Brew 5 (batch #5), Brew 3 (batch #3).')
    expect(text).toContain('keep their plan: Brew 6 (batch #6), Brew 2 (batch #2), Brew 1 (batch #1).')
    expect(text).toContain('choose Plan')
    expect(await fermentationPlanInUse(8)).toBe('These have started and keep their plan: Brew 7 (batch #7).')
    expect(await profileInUse('fermentation', 4)).toBe(
      'These batches use it and are left without it: Brew 5 (batch #5), Brew 3 (batch #3). '
      + 'These have started and keep their plan: Brew 6 (batch #6), Brew 2 (batch #2), Brew 1 (batch #1).'
    )
    expect(await fermentationPlanInUse(99)).toBe('')
  })
})
