/**
 * The brew day alarms once per event, and only once (#324).
 *
 * `useBrewAlarm.spec.ts` covers the noise itself. This file covers the part
 * that decides *when* to make it, and that part is the one with a real way to
 * go wrong: `now` ticks every second, so every "is this due?" condition is
 * true for the whole rest of the brew once it first goes true. A naive
 * implementation beeps every second from the moment the mash finishes until
 * the brewer closes the tab -- and replays every alarm of the day at once on
 * the next page load, because the timers are persisted and the alarms were
 * not.
 *
 * So the assertions are all about the gate rather than the sound:
 *
 *   - one event, one alarm, no matter how long the clock runs past it
 *   - a reload is silent about events that already rang on this device; what
 *     another device rang counts for that one (#425)
 *   - resetting a timer re-arms that timer's events and leaves the other
 *     timer's alone
 *
 * The toast is what is asserted, because it is the cue that does not depend on
 * an AudioContext or a notification permission -- the same reason the brewer
 * gets it.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setLanguage } from '@/lib/translate'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'

import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import { __resetBatchOutbox } from '@/composables/useBatchOutbox'
import { fingerTap, gesture } from '~/test/utils/gesture'
import { batchServer } from '../utils/batchServer'
import { specGlobals } from '../utils/specGlobals'

const MASH_STEPS = [
  { id: 1, name: 'Saccharification', step_temp: 66, step_time: 10, ramp_time: 0 },
]
/** Boil 10 min, one hop in at 10 (i.e. due immediately) and one at 5. */
const BOIL_TIME = 10
const HOPS = [
  { id: 11, name: 'Magnum', amount: 20, use: 'Boil', time: 10 },
  { id: 12, name: 'Cascade', amount: 30, use: 'Boil', time: 5 },
]

const makeBatch = (brewDayState: Record<string, unknown> = {}) => ({
  id: 1,
  batch_name: 'Alarm Test',
  mash_profile_id: 7,
  equipment_id: null as number | null,
  target_water_profile_id: null as number | null,
  recipe: { boil_time: BOIL_TIME },
  inventory_hops: HOPS,
  inventory_miscs: [] as unknown[],
  brew_day_state: brewDayState,
})

let toastCalls: Array<{ message: string; title?: string }>
/**
 * Every wrapper this file mounts, unmounted in afterEach.
 *
 * Not belt-and-braces: the component registers a document-level gesture
 * listener while a timer runs, so a spec that fails before its own
 * `unmount()` leaves that listener attached and the *next* spec sees a
 * phantom AudioContext created by the previous component. That happened
 * while writing these tests and cost a confusing "expected 1, got 2".
 */
let mounted: Array<{ unmount: () => void }> = []

/**
 * A minimal AudioContext, recording the contexts created and the oscillators
 * started. Deliberately NOT installed by default: the default environment for
 * these specs is a browser with no audio at all, so the gate is exercised
 * without it, and a spec that wants audio asks for it.
 *
 * `locked: true` models the state of a real page that has not been activated
 * yet: the context is born `suspended` and `resume()` does not take. That
 * matters because `wrapper.trigger('click')` dispatches an **untrusted**
 * click, which grants no user activation -- so a fake context that reports
 * `running` the moment it is constructed would make every spec that merely
 * opens a phase card look like a spec where the brewer had tapped. `unlock()`
 * is the moment the activation arrives.
 */
const installAudio = ({ locked = false }: { locked?: boolean } = {}) => {
  const contexts: any[] = []
  const oscillators: any[] = []
  let allowResume = !locked
  ;(window as any).AudioContext = vi.fn(function AudioContextStub() {
    const context: any = {
      state: locked ? 'suspended' : 'running',
      currentTime: 0,
      destination: {},
      resume: vi.fn(() => {
        if (allowResume) context.state = 'running'
        return Promise.resolve()
      }),
      close: vi.fn(() => Promise.resolve()),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      createOscillator: vi.fn(() => {
        const osc = {
          type: '',
          frequency: { value: 0 },
          connect: vi.fn(),
          start: vi.fn(),
          stop: vi.fn(),
        }
        oscillators.push(osc)
        return osc
      }),
      createGain: vi.fn(() => ({
        gain: { setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn() },
        connect: vi.fn(),
      })),
    }
    contexts.push(context)
    return context
  })
  return {
    contexts,
    oscillatorStarts: () =>
      oscillators.filter((o) => o.start.mock.calls.length > 0).length,
    /** The user activation arrives: from here on `resume()` succeeds. */
    unlock: () => {
      allowResume = true
    },
  }
}

const installNotification = (permission: NotificationPermission) => {
  const requestPermission = vi.fn(() => Promise.resolve(permission))
  const Ctor: any = vi.fn()
  Ctor.permission = permission
  Ctor.requestPermission = requestPermission
  specGlobals.Notification = Ctor
  return { Ctor, requestPermission }
}

/** The mash steps, and the batch as the server keeps it. */
const answering = (brewDayState: Record<string, unknown>) => {
  const server = batchServer(makeBatch(brewDayState))
  return vi.fn((url: string, init?: RequestInit) =>
    String(url).includes('/mash/')
      ? Promise.resolve({ ok: true, status: 200, statusText: 'OK', json: () => Promise.resolve(MASH_STEPS) })
      : server.fetch(url, init)
  )
}

const mountWorkflow = (brewDayState: Record<string, unknown> = {}) => {
  specGlobals.fetch = answering(brewDayState)
  const wrapper = mount(BrewDayWorkflow, {
    props: { batch: makeBatch(brewDayState) },
    global: {
      stubs: {
        Icon: true,
        BatchProfileTemperatureChart: true,
        Checkbox: true,
        Textarea: true,
        Input: true,
        Label: true,
      },
    },
  })
  mounted.push(wrapper)
  return wrapper
}

/** Open a collapsed phase card by clicking its header. */
const openPhase = async (wrapper: any, label: string) => {
  const header = wrapper
    .findAll('button')
    .find((b: any) => b.text().includes(label))
  if (!header) throw new Error(`no phase header for ${label}`)
  // The page opens on the phase in progress, so it may already be open --
  // a click would then close it.
  if (header.find('.rotate-180').exists()) return
  await header.trigger('click')
  await nextTick()
}

/** Click a button by its visible text. */
const click = async (wrapper: any, text: string) => {
  const button = wrapper
    .findAll('button')
    .find((b: any) => b.text().trim() === text || b.text().includes(text))
  if (!button) throw new Error(`no button "${text}"`)
  await button.trigger('click')
  await nextTick()
}

const answerReset = async (button: string) => {
  const dialog = document.querySelector('[role="alertdialog"]')!
  ;[...dialog.querySelectorAll('button')].find((b) => b.textContent!.trim() === button)!.click()
  await vi.advanceTimersByTimeAsync(20)
}
/** Reset asks first: a double tap on Start landed on it. */
const resetTimer = async (wrapper: any) => {
  await click(wrapper, 'reset')
  await answerReset('Reset timer')
}

/** Run the component's 1s tick for `minutes` of wall clock. */
const advanceMinutes = async (minutes: number) => {
  await vi.advanceTimersByTimeAsync(minutes * 60_000)
  await nextTick()
}

const titles = () => toastCalls.map((t) => t.title)

describe('BrewDayWorkflow alarms', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-22T10:00:00Z'))

    toastCalls = []
    specGlobals.useNuxtApp = vi.fn(() => ({
      $toast: {
        info: (message: string, options?: { title?: string }) =>
          toastCalls.push({ message, title: options?.title }),
        success: vi.fn(),
        error: vi.fn(),
        warning: vi.fn(),
      },
    }))

    // No AudioContext and no Notification: the gate must work regardless, and
    // this is also the shape of a browser that refuses both.
    delete (window as any).AudioContext
    delete (window as any).webkitAudioContext
    delete specGlobals.Notification

    localStorage.clear()
    __resetBatchOutbox()
    specGlobals.fetch = answering({})
  })

  afterEach(() => {
    for (const wrapper of mounted) {
      try {
        wrapper.unmount()
      } catch {
        /* already unmounted by the spec */
      }
    }
    mounted = []
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('alarms once when the mash reaches its planned total, and not again', async () => {
    const wrapper = mountWorkflow()
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)

    await openPhase(wrapper, 'Mashing')
    await click(wrapper, 'Start mashing')

    // Not yet.
    await advanceMinutes(9)
    expect(titles()).not.toContain('Mash complete')

    // Due.
    await advanceMinutes(2)
    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)

    // Still only once, half an hour later -- the condition stays true and the
    // tick keeps running, which is the whole hazard.
    await advanceMinutes(30)
    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)

    wrapper.unmount()
  })

  it('stays silent after a reload about an alarm that already rang here', async () => {
    const saved = { mashStartedAt: new Date(Date.now() - 3_600_000).toISOString() }
    const before = mountWorkflow(saved)
    await advanceMinutes(1)
    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)
    before.unmount()

    mountWorkflow({ ...saved, alarmsFired: { 'mash:complete': true } })
    await advanceMinutes(5)
    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)
  })

  /** A computer that rang upstairs kept the phone beside the kettle silent (#425). */
  describe('with another device that rang already', () => {
    const boiling = (minutesAgo: number, more = {}) => ({
      boilStartedAt: new Date(Date.now() - minutesAgo * 60_000).toISOString(),
      alarmsFired: { 'boil:hop-11': true, 'boil:hop-12': true },
      ...more,
    })

    it('rings here too, once', async () => {
      mountWorkflow(boiling(6))
      await advanceMinutes(2)
      expect(titles()).toEqual(['Add Magnum', 'Add Cascade'])
    })

    it('rings on time when the clock of the other one is ahead', async () => {
      const start = boiling(3, { alarmsFired: { 'boil:hop-11': true } })
      const wrapper = mountWorkflow(start)
      await advanceMinutes(1.35)
      await wrapper.setProps({
        batch: { ...makeBatch(boiling(4.35, { boilStartedAt: start.boilStartedAt })), updated_at: '2027-01-01T00:00:00Z' },
      })
      await advanceMinutes(2)
      expect(titles()).toEqual(['Add Magnum', 'Add Cascade'])
    })

    it('does not go through the brew day again when opened long after it', async () => {
      mountWorkflow(boiling(60, { alarmsFired: { 'boil:hop-11': true, 'boil:hop-12': true, 'boil:complete': true } }))
      await advanceMinutes(2)
      expect(titles()).toEqual([])
    })

    it('rings again for a boil that was started again there', async () => {
      const wrapper = mountWorkflow(boiling(6, { alarmsFired: {} }))
      await advanceMinutes(1)
      await wrapper.setProps({
        batch: { ...makeBatch(boiling(0, { alarmsFired: {} })), updated_at: '2027-01-01T00:00:00Z' },
      })
      await advanceMinutes(6)
      expect(titles()).toEqual(['Add Magnum', 'Add Cascade', 'Add Magnum', 'Add Cascade'])
    })
  })

  it('alarms on a reload for an event that came due while the tab was closed', async () => {
    // Same situation, but nothing recorded as fired: the brewer reloaded
    // during the mash and it has since finished. They should hear it.
    const startedAnHourAgo = new Date(Date.now() - 3_600_000).toISOString()
    const wrapper = mountWorkflow({ mashStartedAt: startedAnHourAgo })
    await nextTick()
    await advanceMinutes(2)

    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)
    wrapper.unmount()
  })

  // ------------------------------------------------------------------------
  // #426: a batch had a mash timer started months ago and never
  // stopped. Every fresh visit, months later, rang "Mash complete -- time to
  // mash out". "Came due while the tab was closed" is meant for the brew in
  // front of the brewer, not for a timer somebody forgot.
  // ------------------------------------------------------------------------

  it('does not ring for a mash that was started months ago', async () => {
    const june = new Date('2026-06-09T20:28:35Z').toISOString()
    const wrapper = mountWorkflow({ mashStartedAt: june })
    await nextTick()
    await advanceMinutes(5)

    expect(titles()).not.toContain('Mash complete')
    expect(titles()).not.toContain('Start heating sparge water')
    wrapper.unmount()
  })

  it('does not ring for a boil that was started yesterday', async () => {
    const yesterday = new Date(Date.now() - 24 * 3_600_000).toISOString()
    const wrapper = mountWorkflow({ boilStartedAt: yesterday })
    await nextTick()
    await advanceMinutes(5)

    expect(titles()).toEqual([])
    wrapper.unmount()
  })

  it('sends nothing to the phone for a stale timer, and writes nothing', async () => {
    const june = new Date('2026-06-09T20:28:35Z').toISOString()
    const wrapper = mountWorkflow({ mashStartedAt: june })
    await nextTick()
    await advanceMinutes(5)

    const calls = (specGlobals.fetch as ReturnType<typeof vi.fn>).mock.calls as [string, RequestInit][]
    expect(
      calls.filter(([url]) => String(url).includes('/notifications/alarm'))
    ).toEqual([])
    // Looking at an old batch must not change it: the stale alarm is skipped,
    // not recorded as fired, so the debounced save of brew_day_state (a PUT to
    // the batch) never runs.
    expect(calls.filter(([, init]) => init?.method === 'PUT')).toEqual([])
    wrapper.unmount()
  })

  it('still rings a little under three hours late', async () => {
    // A 10 min mash started 3 h ago came due 2 h 50 min ago: late, but still
    // this brew day.
    const startedThreeHoursAgo = new Date(Date.now() - 3 * 3_600_000).toISOString()
    const wrapper = mountWorkflow({ mashStartedAt: startedThreeHoursAgo })
    await nextTick()
    await advanceMinutes(2)

    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)
    wrapper.unmount()
  })

  it('rings again after a stale timer is reset and restarted', async () => {
    const june = new Date('2026-06-09T20:28:35Z').toISOString()
    const wrapper = mountWorkflow({ mashStartedAt: june })
    await nextTick()
    await advanceMinutes(2)
    expect(titles()).not.toContain('Mash complete')

    await openPhase(wrapper, 'Mashing')
    await resetTimer(wrapper)
    await click(wrapper, 'Start mashing')
    await advanceMinutes(11)

    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)
    wrapper.unmount()
  })

  it('keeps the timer when a second tap lands on reset, unless that is wanted', async () => {
    const wrapper = mountWorkflow()
    await openPhase(wrapper, 'Boil')
    await click(wrapper, 'Start boil')
    await click(wrapper, 'reset')
    await answerReset('Keep it running')
    expect(wrapper.text()).not.toContain('Start boil')
    await resetTimer(wrapper)
    expect(wrapper.text()).toContain('Start boil')
    wrapper.unmount()
  })

  it('re-arms the mash alarm when the mash timer is reset', async () => {
    const wrapper = mountWorkflow()
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)

    await openPhase(wrapper, 'Mashing')
    await click(wrapper, 'Start mashing')
    await advanceMinutes(11)
    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)

    await resetTimer(wrapper)
    await click(wrapper, 'Start mashing')
    await advanceMinutes(11)
    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(2)

    wrapper.unmount()
  })

  it('saves its language with the timer, for the messages the server sends', async () => {
    setLanguage('sk')
    const wrapper = mountWorkflow()
    await openPhase(wrapper, 'Boil')
    await click(wrapper, 'Start boil')
    setLanguage('en')
    await vi.advanceTimersByTimeAsync(1000)

    const saved = vi.mocked(specGlobals.fetch).mock.calls.map(([, init]: any) => String(init?.body ?? ''))
    expect(saved.some((body: string) => body.includes('boilStartedAt') && body.includes('"alarmLanguage":"sk"'))).toBe(true)
    wrapper.unmount()
  })

  it('alarms once per boil addition, at its own add-point', async () => {
    const wrapper = mountWorkflow()
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)

    await openPhase(wrapper, 'Boil')
    await click(wrapper, 'Start boil')

    // Magnum goes in at 10 min remaining on a 10 min boil, i.e. at once.
    await advanceMinutes(1)
    expect(titles().filter((t) => t === 'Add Magnum')).toHaveLength(1)
    expect(titles()).not.toContain('Add Cascade')

    // Cascade at 5 min remaining = 5 minutes in.
    await advanceMinutes(5)
    expect(titles().filter((t) => t === 'Add Cascade')).toHaveLength(1)

    // Flame out at 10 minutes.
    await advanceMinutes(6)
    expect(titles().filter((t) => t === 'Boil complete')).toHaveLength(1)

    // Everything stays at exactly one.
    await advanceMinutes(20)
    expect(titles().filter((t) => t === 'Add Magnum')).toHaveLength(1)
    expect(titles().filter((t) => t === 'Add Cascade')).toHaveLength(1)
    expect(titles().filter((t) => t === 'Boil complete')).toHaveLength(1)

    wrapper.unmount()
  })

  it('does not ring for an addition that is ticked off already (#429)', async () => {
    mountWorkflow({
      boilStartedAt: new Date(Date.now() - 4.5 * 60_000).toISOString(),
      boilAdditionsDone: { 'hop-11': true, 'hop-12': true },
    })
    await advanceMinutes(8)
    expect(titles()).toEqual(['Boil complete'])
  })

  it('resetting the boil timer does not re-arm the mash alarm', async () => {
    // The keys are namespaced per timer precisely so this cannot happen.
    const wrapper = mountWorkflow()
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)

    await openPhase(wrapper, 'Mashing')
    await click(wrapper, 'Start mashing')
    await advanceMinutes(11)
    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)

    // Collapse Mashing before opening Boil: both phases label their reset
    // control "reset", so this keeps exactly one in the DOM and the click
    // below cannot silently hit the wrong timer -- which is the thing being
    // tested.
    await openPhase(wrapper, 'Mashing')
    await openPhase(wrapper, 'Boil')
    await click(wrapper, 'Start boil')
    await advanceMinutes(11)
    await resetTimer(wrapper)

    await advanceMinutes(10)
    expect(titles().filter((t) => t === 'Mash complete')).toHaveLength(1)

    wrapper.unmount()
  })

  // ------------------------------------------------------------------------
  // The reload case: a page that loads with a timer already running never
  // sees a Start click, because the button is hidden while the timer runs.
  // Before this was fixed, every remaining addition was silent for the rest
  // of the boil, with nothing on screen to say so.
  // ------------------------------------------------------------------------

  describe('a boil already running when the page loads', () => {
    /** A boil started 30s ago: the 2 min hop is due, the 1 min one is not. */
    const runningBoil = () => ({
      boilStartedAt: new Date(Date.now() - 30_000).toISOString(),
    })

    it('makes no sound, and says so, until the brewer touches the page', async () => {
      // `locked`: the page has had no user activation, so nothing it does can
      // move a context to `running`.
      const audio = installAudio({ locked: true })
      const wrapper = mountWorkflow(runningBoil())
      await nextTick()
      await advanceMinutes(1)

      // The alarm still *happened* -- the toast and the notification do not
      // need an unlocked context. Only the tone is missing.
      expect(titles()).toContain('Add Magnum')
      expect(audio.oscillatorStarts()).toBe(0)

      await openPhase(wrapper, 'Boil')
      expect(wrapper.find('[data-testid="sound-off-cue"]').exists()).toBe(true)

      wrapper.unmount()
    })

    it('sounds for the next addition once the brewer taps anywhere', async () => {
      const audio = installAudio()
      const wrapper = mountWorkflow(runningBoil())
      await nextTick()

      // One finger tap on the page, in the order a browser sends it -- not on
      // a button, and not a Start press. Round 3 dispatched a bare
      // `pointerdown`, which on a touch screen is not a user activation at
      // all; this is the gesture the brewer actually makes.
      fingerTap()
      await nextTick()

      expect(audio.contexts).toHaveLength(1)

      // Cascade goes in at 5 min remaining on a 10 min boil, i.e. 5 minutes
      // in; the boil is already 30s old, so 6 more minutes clears it. This is
      // the addition that was silent before the fix.
      await advanceMinutes(6)
      expect(titles()).toContain('Add Cascade')
      expect(audio.oscillatorStarts()).toBeGreaterThan(0)

      await openPhase(wrapper, 'Boil')
      expect(wrapper.find('[data-testid="sound-off-cue"]').exists()).toBe(false)

      wrapper.unmount()
    })

    it('does not prompt for notification permission from that tap', async () => {
      installAudio()
      const notification = installNotification('default')
      const wrapper = mountWorkflow(runningBoil())
      await nextTick()

      fingerTap()
      await nextTick()

      expect(notification.requestPermission).not.toHaveBeenCalled()
      wrapper.unmount()
    })

    it('removes the document listener when the component unmounts', async () => {
      const audio = installAudio()
      const wrapper = mountWorkflow(runningBoil())
      await nextTick()
      wrapper.unmount()

      // All five listener types, not just the one round 3 registered.
      fingerTap()
      gesture('keydown')
      await nextTick()

      expect(audio.contexts).toHaveLength(0)
    })

    it('shows no cue on a browser that has no audio to offer', async () => {
      // No `installAudio()`: there is no `AudioContext` constructor at all, so
      // "tap anywhere to turn it on" would be advice that cannot work. The
      // toast is the cue that still holds there.
      const wrapper = mountWorkflow(runningBoil())
      await nextTick()
      await advanceMinutes(1)

      expect(titles()).toContain('Add Magnum')
      await openPhase(wrapper, 'Boil')
      expect(wrapper.find('[data-testid="sound-off-cue"]').exists()).toBe(false)

      wrapper.unmount()
    })

    it('shows no cue when no timer is running', async () => {
      const wrapper = mountWorkflow()
      await nextTick()
      await vi.advanceTimersByTimeAsync(0)
      await openPhase(wrapper, 'Boil')

      expect(wrapper.find('[data-testid="sound-off-cue"]').exists()).toBe(false)
      wrapper.unmount()
    })
  })

  // Mash here is one 10 min step with no ramp. A 4 min sparge heat-up must
  // ring at 6 min into the mash, once.
  it('rings once to start heating the sparge water, counted back from the mash end', async () => {
    const wrapper = mountWorkflow({ spargeHeatMinutes: 4 })
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)

    await openPhase(wrapper, 'Mashing')
    await click(wrapper, 'Start mashing')

    await advanceMinutes(5)
    expect(titles()).not.toContain('Start heating sparge water')

    await advanceMinutes(2)
    expect(titles().filter((t) => t === 'Start heating sparge water')).toHaveLength(1)

    await advanceMinutes(10)
    expect(titles().filter((t) => t === 'Start heating sparge water')).toHaveLength(1)
    expect(wrapper.find('[data-testid="sparge-heat"]').text()).toContain('Alarm at 6 min')
  })

  it('has no sparge alarm when the heat-up time is cleared', async () => {
    const wrapper = mountWorkflow({ spargeHeatMinutes: 0 })
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)
    await openPhase(wrapper, 'Mashing')
    await click(wrapper, 'Start mashing')
    await advanceMinutes(12)
    expect(titles()).not.toContain('Start heating sparge water')
  })

  it('keeps an emptied heat-up box empty when the page is opened again (#304)', async () => {
    const wrapper = mountWorkflow()
    await openPhase(wrapper, 'Mashing')
    const box = () => wrapper.find('[data-testid="sparge-heat"] input')
    expect((box().element as HTMLInputElement).value).toBe('45')
    await box().setValue('')
    await vi.advanceTimersByTimeAsync(700)
    // Saved as something of its own: null would leave no trace of it.
    const puts = (specGlobals.fetch.mock.calls as any[][]).filter(([, init]) => init?.method === 'PUT')
    const saved = JSON.parse(puts.at(-1)![1].body).brew_day_state
    expect(saved).toMatchObject({ spargeHeatMinutes: 'off' })

    const again = mountWorkflow(saved)
    await openPhase(again, 'Mashing')
    const reopened = again.find('[data-testid="sparge-heat"]')
    expect((reopened.find('input').element as HTMLInputElement).value).toBe('')
    expect(reopened.text()).not.toContain('Alarm at')
  })

  it('does not alarm for a timer that was never started', async () => {
    const wrapper = mountWorkflow()
    await nextTick()
    await advanceMinutes(120)

    expect(toastCalls).toEqual([])
    wrapper.unmount()
  })

  it('alarms with no AudioContext and no Notification in the browser', async () => {
    // Already the state set up in beforeEach; asserted explicitly because the
    // visible cue is the one thing a brewer is promised unconditionally.
    expect((window as any).AudioContext).toBeUndefined()
    expect(specGlobals.Notification).toBeUndefined()

    const wrapper = mountWorkflow()
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)

    await openPhase(wrapper, 'Mashing')
    await click(wrapper, 'Start mashing')
    await advanceMinutes(11)

    expect(titles()).toContain('Mash complete')
    wrapper.unmount()
  })

  describe('relay to ntfy', () => {
    /** The bodies POSTed to the alarm relay, in order. */
    const relayed = () =>
      ((specGlobals.fetch as ReturnType<typeof vi.fn>).mock.calls as [string, RequestInit][])
        .filter(([url]) => String(url).includes('/notifications/alarm'))
        .map(([url, init]) => ({
          url: String(url),
          method: init?.method,
          body: JSON.parse(String(init?.body)),
        }))

    it('posts each alarm once to the batch relay, with the timer run', async () => {
      const wrapper = mountWorkflow()
      await nextTick()
      await vi.advanceTimersByTimeAsync(0)

      await openPhase(wrapper, 'Mashing')
      await click(wrapper, 'Start mashing')
      await advanceMinutes(11)
      await advanceMinutes(10)

      const mash = relayed().filter((r) => r.body.key === 'mash:complete')
      expect(mash).toHaveLength(1)
      expect(mash[0].url).toBe('http://localhost:8000/batches/1/notifications/alarm')
      expect(mash[0].method).toBe('POST')
      expect(mash[0].body).toMatchObject({ title: 'Mash complete' })
      expect(typeof mash[0].body.run).toBe('string')
      wrapper.unmount()
    })

    it('a failing relay does not stop the alarm in the browser', async () => {
      specGlobals.fetch = vi.fn((url: string) =>
        String(url).includes('/notifications/alarm')
          ? Promise.reject(new TypeError('offline'))
          : Promise.resolve({
              ok: true,
              status: 200,
              statusText: 'OK',
              json: () => Promise.resolve(String(url).includes('/mash/') ? MASH_STEPS : {}),
            })
      )
      const wrapper = mountWorkflow()
      await nextTick()
      await vi.advanceTimersByTimeAsync(0)

      await openPhase(wrapper, 'Mashing')
      await click(wrapper, 'Start mashing')
      await advanceMinutes(11)

      expect(titles()).toContain('Mash complete')
      expect(relayed().length).toBeGreaterThan(0)
      wrapper.unmount()
    })
  })
})
