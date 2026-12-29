/**
 * The API numbers its batches and the address is text ('7'), so a save asked
 * for with one must find the other: the list kept the status from before, and
 * a deleted batch stayed in it.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useBatches } from '@/composables/useBatches'

const batch = (id: number, status: string) => ({ id, batch_name: `Batch ${id}`, status })
let answer: unknown

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => ({
    ok: true, status: 200, statusText: 'OK', headers: new Headers({ 'content-type': 'application/json' }),
    json: async () => answer, text: async () => JSON.stringify(answer),
  })))
  const { batches, currentBatch } = useBatches()
  batches.value = [batch(7, 'fermenting'), batch(8, 'planning')] as never
  currentBatch.value = batch(7, 'fermenting') as never
})

const statuses = () => useBatches().batches.value.map((b) => b.status)

describe('a batch asked for by the text in the address', () => {
  it.each([
    ['its status', () => useBatches().updateStatus('7', { status: 'conditioning' } as never)],
    ['its conditioning record', () => useBatches().updateConditioning('7', { conditioning_temp_c: 4 } as never)],
  ])('has %s saved in the list and on the page', async (_what, save) => {
    answer = batch(7, 'conditioning')
    await save()
    expect(statuses()).toEqual(['conditioning', 'planning'])
    expect(useBatches().currentBatch.value?.status).toBe('conditioning')
  })

  it('is packaged in the list, too', async () => {
    answer = { batch: batch(7, 'packaging') }
    await useBatches().packageBatch('7', {} as never)
    expect(statuses()).toEqual(['packaging', 'planning'])
  })

  it('leaves the list and the page when it is deleted', async () => {
    answer = {}
    await useBatches().remove('7')
    expect(statuses()).toEqual(['planning'])
    expect(useBatches().currentBatch.value).toBeNull()
  })

  it('does not take the place of another batch opened while it was being saved', async () => {
    answer = batch(7, 'conditioning')
    const saving = useBatches().updateStatus('7', { status: 'conditioning' } as never)
    useBatches().currentBatch.value = batch(8, 'planning') as never
    await saving
    expect(useBatches().currentBatch.value?.id).toBe(8)
    expect(statuses()).toEqual(['conditioning', 'planning'])
  })

  it('is not replaced, nor called missing, by the late answer for one that was left (#353)', async () => {
    const late: Record<string, (reply: unknown) => void> = {}
    vi.stubGlobal('fetch', vi.fn((url: string) => new Promise((resolve) => { late[url.slice(-1)] = resolve })))
    const reply = (ok: boolean, body: unknown) => ({ ok, status: ok ? 200 : 500, statusText: '', json: async () => body })
    for (const ok of [true, false]) {
      const { fetchOne, currentBatch, error, loading } = useBatches()
      const [left, opened] = [fetchOne('7'), fetchOne('8')]
      late['8'](reply(true, batch(8, 'planning')))
      await opened
      late['7'](reply(ok, ok ? batch(7, 'fermenting') : { detail: 'gone' }))
      await left
      expect(currentBatch.value?.id).toBe(8)
      expect(error.value).toBeNull()
      expect(loading.value).toBe(false)
    }
  })
})
