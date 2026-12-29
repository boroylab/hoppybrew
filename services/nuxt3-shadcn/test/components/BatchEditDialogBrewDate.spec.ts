/**
 * The brew date in the "Edit Batch" dialog is the brewer's own clock.
 *
 * The box is an `<input type="datetime-local">`, which shows and returns local
 * wall-clock time. It was filled from `toISOString()`, the UTC clock: in
 * Central Europe a 09:00 brew read 08:00, and Save sent that hour back as if it
 * were local -- so every save of the dialog, even one that only renamed the
 * batch, moved the brew date an hour earlier (two in summer).
 *
 * The API stores UTC and answers with `Z`; a time without a zone is taken for
 * UTC. So the typed time is sent as the instant it means (#239).
 *
 * The whole file runs in Europe/Berlin. In UTC the two clocks agree and
 * every assertion here would pass against the broken code, so the first test
 * checks that the zone really took effect.
 */
import { describe, expect, it, vi } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { mount } from '@vue/test-utils'

import BatchEditDialog from '@/components/batch/BatchEditDialog.vue'

const ORIGINAL_TZ = process.env.TZ
process.env.TZ = 'Europe/Berlin'

// The dialog renders in place (no portal), so the form can be read and filled.
vi.mock('@/components/ui/dialog', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Dialog: pass,
    DialogContent: pass,
    DialogDescription: pass,
    DialogFooter: pass,
    DialogHeader: pass,
    DialogTitle: pass,
  }
})

const BATCH = {
  id: 34,
  batch_name: 'Winter Porter',
  brewer: 'Alice',
  batch_size: 23,
  // What the API sends: 09:00:42 in Berlin.
  brew_date: '2026-12-06T08:00:42Z',
}

const mountDialog = (batch: Record<string, unknown> = BATCH) =>
  mount(BatchEditDialog, { props: { open: true, batch: asBatch(batch) } })

const dateBox = (wrapper: ReturnType<typeof mountDialog>) =>
  wrapper.get('input[type="datetime-local"]')
const save = async (wrapper: ReturnType<typeof mountDialog>) => {
  const button = wrapper.findAll('button').find((b) => b.text() === 'Save')!
  await button.trigger('click')
  return wrapper.emitted('save')!.at(-1)![0] as Record<string, unknown>
}

describe('the edit batch dialog keeps the brew date in local time', () => {
  it('runs in a zone where local time and UTC differ', () => {
    expect(new Date('2026-12-06T09:00:42').toISOString()).toBe(
      '2026-12-06T08:00:42.000Z'
    )
  })

  it('shows the brew date at its local time, not an hour early', () => {
    const wrapper = mountDialog()
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe(
      '2026-12-06T09:00'
    )
  })

  it('shows a summer brew date at its local time too (UTC+2)', () => {
    const wrapper = mountDialog({ ...BATCH, brew_date: '2026-07-04T08:30:00Z' })
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe(
      '2026-07-04T10:30'
    )
  })

  it('shows an instant that carries an offset at the local time it means', () => {
    // 08:15 UTC is 09:15 in Berlin in December.
    const wrapper = mountDialog({ ...BATCH, brew_date: '2026-12-06T08:15:00Z' })
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe(
      '2026-12-06T09:15'
    )
  })

  it('does not send the brew date when only the name was changed', async () => {
    const wrapper = mountDialog()
    await wrapper.findAll('input')[0].setValue('Winter Porter II')

    const sent = await save(wrapper)
    expect(sent).toEqual({ batch_name: 'Winter Porter II' })
    // The stored 09:00:42 is neither moved nor rounded to the minute.
    expect(sent).not.toHaveProperty('brew_date')
  })

  // What was typed is what is shown: the answer goes through the box again.
  it.each([
    ['2026-12-07T14:30', '2026-12-07T13:30:00.000Z'],
    ['2026-07-23T09:00', '2026-07-23T07:00:00.000Z'],
    // Late in the evening it stays on its day.
    ['2026-12-23T23:30', '2026-12-23T22:30:00.000Z'],
    // Midnight UTC, which on its own would read as the day without a time.
    ['2026-12-23T01:00', '2026-12-23T00:00:01Z'],
    // A day without a time stays one.
    ['2026-12-23T00:00', '2026-12-23'],
  ])('sends %s as %s, and shows it again', async (typed, stored) => {
    const wrapper = mountDialog()
    await dateBox(wrapper).setValue(typed)
    expect((await save(wrapper)).brew_date).toBe(stored)

    const again = mountDialog({ ...BATCH, brew_date: stored })
    expect((dateBox(again).element as HTMLInputElement).value).toBe(typed)
  })

  it('shows a day the new-batch form stored as that day', () => {
    const wrapper = mountDialog({ ...BATCH, brew_date: '2026-12-26T00:00:00Z' })
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe('2026-12-26T00:00')
  })

  it('does not send an emptied brew date (the column is NOT NULL)', async () => {
    const wrapper = mountDialog()
    await dateBox(wrapper).setValue('')

    expect(await save(wrapper)).not.toHaveProperty('brew_date')
  })

  it('follows the batch when it is reloaded after a save', async () => {
    const wrapper = mountDialog()
    await wrapper.setProps({
      open: false,
      batch: asBatch({ ...BATCH, brew_date: '2026-12-07T13:30:00Z' }),
    })
    await wrapper.setProps({ open: true })
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe(
      '2026-12-07T14:30'
    )
    expect(await save(wrapper)).not.toHaveProperty('brew_date')
  })

  it('opens with what is stored, not with an edit that was cancelled (#236)', async () => {
    const wrapper = mountDialog()
    const [name, , size] = wrapper.findAll('input')
    await size.setValue(46)
    await wrapper.findAll('button').find((b) => b.text() === 'Cancel')!.trigger('click')
    await wrapper.setProps({ open: false })
    await wrapper.setProps({ open: true })

    expect((size.element as HTMLInputElement).value).toBe('23')
    await name.setValue('Winter Porter II')
    // No size at all: only what was changed since the window opened is saved.
    expect(await save(wrapper)).toEqual({ batch_name: 'Winter Porter II' })
  })

  it('keeps what is typed when the batch is reloaded under the open window', async () => {
    const wrapper = mountDialog()
    await wrapper.findAll('input')[1].setValue('Sam')
    // A save that scaled the batch and was then refused reloads it.
    await wrapper.setProps({ batch: asBatch({ ...BATCH, batch_size: 25 }) })
    expect(await save(wrapper)).toEqual({ brewer: 'Sam' })
  })

  it('leaves the process zone as it found it', () => {
    if (ORIGINAL_TZ === undefined) delete process.env.TZ
    else process.env.TZ = ORIGINAL_TZ
    expect(process.env.TZ).toBe(ORIGINAL_TZ)
  })
})
