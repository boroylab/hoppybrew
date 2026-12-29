/**
 * The open brew-day page and the server ring the same alarms at the same
 * moments, in the same words (#213). The server's half is
 * `services/backend/tests/test_modules/test_brew_day_alarms.py`.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, reactive, ref } from 'vue'
import { restoreBrewDayState } from '@/composables/brewDay'
import { useBrewDayAlarms } from '@/composables/useBrewDayAlarms'
import { useBrewDayBoil } from '@/composables/useBrewDayBoil'
import { useBrewDayClock } from '@/composables/useBrewDayClock'
import { useBrewDayMash } from '@/composables/useBrewDayMash'
import { specGlobals } from '../utils/specGlobals'

interface Case {
  name: string
  timer: 'mash' | 'boil'
  state: Record<string, unknown>
  steps?: unknown[]
  heat_profile?: unknown
  boil_time?: number | null
  hops?: []
  miscs?: []
  alarms: { key: string; after: number; title: string; body: string }[]
}
const { cases } = JSON.parse(
  readFileSync(resolve(__dirname, '../../../backend/tests/fixtures/brew_day_alarms_contract.json'), 'utf-8')
) as { cases: Case[] }

const START = Date.parse('2026-12-10T08:00:00Z')

describe('the brew-day alarms of the page', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.useFakeTimers()
    vi.setSystemTime(START)
    specGlobals.useNuxtApp = vi.fn(() => ({}))
  })
  afterEach(() => vi.useRealTimers())

  it.each(cases)('are those of the server: $name', async (given) => {
    const rung: Case['alarms'] = []
    specGlobals.fetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      if (url.includes('/notifications/alarm')) {
        const { key, title, body } = JSON.parse(String(init.body))
        rung.push({ key, title, body, after: (Date.now() - START) / 60_000 })
      }
      const answer = url.includes('/steps') ? (given.steps ?? []) : url.includes('/equipment-profiles/') ? { heat_profile: given.heat_profile } : {}
      return { ok: true, status: 200, statusText: '', json: async () => answer }
    })

    const batch = () => ({ id: 1, mash_profile_id: 2, equipment_id: 3, recipe: { boil_time: given.boil_time } })
    const state = reactive(
      restoreBrewDayState({ ...given.state, [`${given.timer}StartedAt`]: new Date(START).toISOString() })
    )
    const host = mount(
      defineComponent({
        setup() {
          const clock = useBrewDayClock(state)
          const mash = useBrewDayMash(batch, state)
          const boil = useBrewDayBoil(batch, state, ref(given.hops ?? []), ref(given.miscs ?? []), clock)
          useBrewDayAlarms(batch, state, { ...clock, ...mash, ...boil })
          return { clock, mash, render: () => h('div') }
        },
        render: () => h('div'),
      })
    )
    const { clock, mash } = host.vm as unknown as { clock: ReturnType<typeof useBrewDayClock>; mash: ReturnType<typeof useBrewDayMash> }
    await mash.loadMashSteps()
    await mash.loadEquipment()

    // A quarter of a minute at a time.
    for (let at = 0; at <= 120 * 60_000; at += 15_000) {
      vi.setSystemTime(START + at)
      ;(clock.now as unknown as { value: number }).value = START + at
      await nextTick()
    }
    host.unmount()

    expect(rung.map(({ key, title, body }) => ({ key, title, body }))).toEqual(
      given.alarms.map(({ key, title, body }) => ({ key, title, body }))
    )
    rung.forEach((alarm, i) => expect(Math.abs(alarm.after - given.alarms[i]!.after)).toBeLessThanOrEqual(0.25))
  })
})
