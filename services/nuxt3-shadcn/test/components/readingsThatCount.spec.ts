/**
 * What the pages leave out and what they ask: values no beer has (#312) and
 * dates in the future or before the brew day (#313). The server decides what
 * counts (`modules/readings_that_count.py`); here is what a brewer sees of it.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import FermentationLeftOut from '@/components/batch/fermentation/FermentationLeftOut.vue'
import FermentationReadingsTable from '@/components/batch/FermentationReadingsTable.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import {
  dateQuestion,
  firstReadingDay,
  readingFormFrom,
  readingPayload,
  readingSummaryRows,
} from '@/composables/fermentationTracker'
import { conditioningChartData } from '@/composables/fermentationSeries/conditioning'
import { countedReadings } from '@/composables/fermentationSeries/counted'
import type { FermentationReading } from '@/composables/useFermentationReadings'
import { atBrewerTime, restoreClock } from '../utils/brewerClock'
import { specGlobals } from '../utils/specGlobals'

vi.mock('@/lib/echarts', () => ({
  drawChart: vi.fn(() => ({ destroy: vi.fn(), setOption: vi.fn() })),
}))
vi.mock('@/components/ui/dialog', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Dialog: pass, DialogContent: pass, DialogDescription: pass,
    DialogFooter: pass, DialogHeader: pass, DialogTitle: pass,
  }
})

const reading = (id: number, more: Partial<FermentationReading> = {}): FermentationReading => ({
  id, batch_id: 34, timestamp: `2026-12-${String(id).padStart(2, '0')}T12:00:00Z`,
  source: 'manual', device_id: null, impossible: [], in_future: false, ...more,
})
const global = { stubs: { Icon: true, NuxtLink: { template: '<a><slot /></a>' } } }

describe('the readings that count', () => {
  const rows = [
    reading(20, { temperature: 3.1, pressure_bar: 0.75 }),
    reading(21, { temperature: 85, pressure_bar: 0.8, impossible: ['temperature'] }),
    reading(22, { temperature: -127, impossible: ['temperature'] }),
    reading(23, { temperature: 9, excluded: true }),
    reading(30, { temperature: 12, in_future: true }),
  ]

  it('keep what is good of a reading, and drop one with nothing left', () => {
    expect(countedReadings(rows).map((r) => [r.id, r.temperature, r.pressure_bar])).toEqual([
      [20, 3.1, 0.75],
      [21, null, 0.8],
    ])
    // The list itself still says what was sent.
    expect(rows[1].temperature).toBe(85)
  })

  it('make the conditioning chart, which says what it leaves out', () => {
    const data = conditioningChartData(rows)
    expect(data.reading_id).toEqual([20, 21])
    expect(data.temperature).toEqual([3.1, null])
    expect(data.future_reading_id).toEqual([30])
    expect(data.impossible_temperature).toEqual([
      { reading_id: 21, value: 85 },
      { reading_id: 22, value: -127 },
    ])
  })

  it('say when the last one was, not when one is still to come', () => {
    expect(readingSummaryRows(rows, {})[0]).toMatchObject({ count: 5, last: rows[3].timestamp })
  })
})

describe('the note under the chart', () => {
  const data = (more: object) => ({
    timestamps: [], gravity: [], temperature: [], ph: [], abv: [], attenuation: [], ...more,
  })
  const note = (more: object) =>
    mount(FermentationLeftOut, { props: { data: data(more), deviceNames: { '1': 'Float A' } }, global })

  it('is not there when everything counts', () => {
    expect(note({}).find('[data-testid="left-out-note"]').exists()).toBe(false)
  })

  it('names the value, and Plato only where it looks like it', () => {
    const values = [{ reading_id: 1, value: 0 }, { reading_id: 2, value: 30.5 }]
    const plain = note({ impossible_gravity: values })
    expect(plain.get('[data-testid="left-out-gravity"]').text()).toContain('2 readings: a value like 30.500')
    expect(plain.find('[data-testid="left-out-plato"]').exists()).toBe(false)
    const plato = note({ impossible_gravity: values, plato_device_id: [1] })
    expect(plato.get('[data-testid="left-out-plato"]').text()).toContain('Float A')
  })

  it('says a unit that is set wrong, also when every gravity is possible (#335)', () => {
    expect(note({ sg_device_id: [1] }).get('[data-testid="left-out-sg"]').text()).toContain('Float A')
    expect(note({ other_unit_device_id: [1] }).get('[data-testid="left-out-other-unit"]').text()).toContain('Float A')
  })

  it('says a failed thermometer and a date to come, and leads to the readings', async () => {
    const wrapper = note({ impossible_temperature: [{ reading_id: 3, value: -127 }], future_reading_id: [4] })
    expect(wrapper.get('[data-testid="left-out-temperature"]').text()).toContain('-127.0 °C')
    expect(wrapper.get('[data-testid="left-out-future"]').text()).toContain('1 reading')
    await wrapper.get('[data-testid="left-out-open"]').trigger('click')
    expect(wrapper.emitted('open-readings')).toHaveLength(1)
  })
})

describe('the readings table', () => {
  it('shows what was sent, with the reason it does not count', () => {
    const wrapper = mount(FermentationReadingsTable, {
      props: {
        batchId: 34,
        deviceNames: {},
        readings: [
          reading(1, { gravity: 30.5, impossible: ['gravity'] }),
          reading(2, { gravity: 1.01, in_future: true }),
          // Lying flat is said already.
          reading(3, { gravity: 8.5, impossible: ['gravity'], source: 'device', raw: { angle: 89 } }),
        ],
      },
      global,
    })
    const row = (id: number) => wrapper.get(`[data-reading-id="${id}"]`)
    expect(row(1).text()).toContain('30.500')
    expect(row(1).find('[data-testid="flag-impossible"]').exists()).toBe(true)
    expect(row(2).find('[data-testid="flag-future"]').exists()).toBe(true)
    expect(row(3).find('[data-testid="flag-impossible"]').exists()).toBe(false)
  })

  it('draws a long fermentation in parts, and ticks and sorts all of it (#442)', async () => {
    const readings = Array.from({ length: 1804 }, (_, i) =>
      reading(i + 1, { timestamp: new Date(Date.UTC(2026, 11, 1) + i * 300000).toISOString(), gravity: 1.05 - i / 1e5 })
    )
    const wrapper = mount(FermentationReadingsTable, { props: { batchId: 34, deviceNames: {}, readings }, global })
    const rows = () => wrapper.findAll('[data-reading-id]')
    const more = () => wrapper.find('[data-testid="readings-more"]')
    expect(rows()).toHaveLength(200)
    expect(rows()[0].attributes('data-reading-id')).toBe('1804')
    expect(more().text()).toContain('200 of 1804')
    await more().get('button').trigger('click')
    expect(rows()).toHaveLength(400)

    await wrapper.get('[data-testid="readings-select-all"]').trigger('change')
    expect(wrapper.get('[data-testid="readings-bulk-bar"]').text()).toContain('1804 selected')
    // Oldest first: the first part again, from the other end.
    await wrapper.get('[data-testid="sort-time"]').trigger('click')
    expect(rows()).toHaveLength(200)
    expect(rows()[0].attributes('data-reading-id')).toBe('1')
    // What fits needs no button.
    await wrapper.setProps({ readings: readings.slice(0, 200) })
    expect(more().exists()).toBe(false)
  })

  it('an impossible gravity nobody touched is not sent again with a note or Hide', () => {
    const wrong = reading(1, { gravity: 30.5, impossible: ['gravity'] })
    const form = { ...readingFormFrom(wrong), excluded: true }
    expect(readingPayload(form, wrong)).not.toHaveProperty('gravity')
    expect(readingPayload({ ...form, gravity: '1.050' }, wrong).gravity).toBe(1.05)
  })
})

describe('the question about a date', () => {
  // 00:30 on 12 December in Berlin, still the 11th in UTC.
  beforeEach(() => atBrewerTime())
  afterEach(restoreClock)
  const NOW = '2026-12-12T00:30'
  const ask = (typed: string, firstDay: string | null = '2026-12-05', offered = NOW) =>
    dateQuestion(typed, offered, firstDay)

  it('is never about now, whatever the clocks and the planned brew day say', () => {
    expect(ask(NOW)).toBeNull()
    expect(ask('2026-12-12T00:31')).toBeNull()
    expect(ask('2026-12-12T00:38')).toBeNull()
    // Planned for tomorrow, brewed today.
    expect(ask('2026-12-12T00:10', '2026-12-13')).toBeNull()
  })

  it('is about a date in the future', () => {
    expect(ask('2026-12-12T02:00')).toContain('in the future')
    expect(ask('2027-12-11T20:00')).toContain('11 Dec 2027')
  })

  it('is about a day before the brew day, on the brewer\'s calendar', () => {
    expect(ask('2026-12-05T00:15')).toBeNull()
    expect(ask('2026-12-04T23:45')).toContain('before the brew day, 5 Dec 2026')
    expect(ask('2025-12-12T00:30')).toContain('12 Dec 2025')
    expect(ask('2025-12-12T00:30', null)).toBeNull()
  })

  it('is not about a time that was there already', () => {
    expect(ask('2025-12-12T00:30', '2026-12-05', '2025-12-12T00:30')).toBeNull()
  })

  it('counts from the brew day or the pitch, whichever was first', () => {
    // A brew date is a day; the pitch is a moment, 00:30 on the 5th in Berlin.
    expect(firstReadingDay('2026-12-06T00:00:00Z', '2026-12-04T23:30:00Z')).toBe('2026-12-05')
    expect(firstReadingDay('2026-12-04T23:00:00Z', null)).toBe('2026-12-05')
    expect(firstReadingDay(null, null)).toBeNull()
  })
})

describe('saving a reading with a date that looks wrong', () => {
  let posted: any[]
  beforeEach(() => {
    atBrewerTime()
    posted = []
    localStorage.clear()
    specGlobals.fetch = vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === 'POST') posted.push(JSON.parse(String(init.body)))
      const body = url.includes('/chart-data')
        ? { timestamps: [], gravity: [], temperature: [], ph: [], abv: [], attenuation: [] }
        : []
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) })
    })
  })
  afterEach(() => {
    document.body.innerHTML = ''
    restoreClock()
  })

  const open = async () => {
    const wrapper = mount(FermentationTracker, {
      props: { batchId: 34, brewDate: '2026-12-05T00:00:00Z' }, global, attachTo: document.body,
    })
    await flushPromises()
    await wrapper.get('[data-testid="add-reading"]').trigger('click')
    await flushPromises()
    await wrapper.get('#reading-temperature').setValue('19')
    const save = async () => {
      await wrapper.get('[data-testid="reading-save"]').trigger('click')
      await flushPromises()
    }
    const question = () => wrapper.find('[data-testid="reading-ask-date"]')
    return { wrapper, save, question }
  }

  it('saves one typed now at once', async () => {
    const { save, question } = await open()
    await save()
    expect(question().exists()).toBe(false)
    expect(posted[0].timestamp).toBe('2026-12-11T23:30:00.000Z')
  })

  it('asks first, forgets the question with another date, and saves when told again', async () => {
    const { wrapper, save, question } = await open()
    await wrapper.get('#reading-time').setValue('2026-12-30T10:00')
    await save()
    expect(posted).toEqual([])
    expect(question().text()).toContain('30 Dec 2026')

    await wrapper.get('#reading-time').setValue('2025-12-11T10:00')
    expect(question().exists()).toBe(false)
    await save()
    expect(posted).toEqual([])
    expect(question().text()).toContain('before the brew day')

    await save()
    expect(posted.map((body) => body.timestamp)).toEqual(['2025-12-11T09:00:00.000Z'])
  })
})
