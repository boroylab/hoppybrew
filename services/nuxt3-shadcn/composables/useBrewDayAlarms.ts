/**
 * The brew-day alarm (#324): when to ring, once, and where to send it.
 *
 * Three moments a brewer must not miss -- a hop addition coming due, the boil
 * reaching its planned length, and the mash reaching its planned total -- plus
 * the sparge kettle's head start. The timers already know all of them; this
 * is that knowledge leaving the screen.
 *
 * `lib/rungAlarms.ts` is the whole correctness story. `now` ticks every second,
 * so every condition below is true for the entire remainder of the brew once it
 * first goes true. Firing is therefore gated on what this device remembers to
 * have rung, which makes the alarm once-only across a re-render, a reload, and
 * a reopened batch alike, and still tells the brewer on every device (#425).
 * It remembers the start of the timer too, so one started anew rings anew.
 *
 * `alarmsFired`, saved with the batch, only says that some device has told the
 * brewer: one opened long after that does not go through the brew day again.
 *
 * Extracted from BrewDayWorkflow.vue (#66). Called from the workflow's setup,
 * never from a phase card: the watch on `now` must keep running while every
 * card is collapsed.
 */
import { computed, watch, type Ref } from 'vue'
import { useNotifications } from '@/composables/useNotifications'
import {
  ALARM_STALE_AFTER_MIN,
  type BoilAddition,
  type BrewDayBatchSource,
  type BrewDayState,
} from '@/composables/brewDay'
import { decimalMark } from '@/lib/numbers'
import { hasRung, noteRung } from '@/lib/rungAlarms'
import { tx } from '@/lib/translate'

/** As late as the server still sends one (`SEND_FOR` in modules/brew_day_alarms.py). */
const RUNG_ELSEWHERE_MIN = 30

export interface BrewDaySchedule {
  now: Ref<number>
  mashElapsedMin: Ref<number | null>
  /** When the mash ends, ramps included; null while a step has no time: nothing rings then. */
  plannedMashEndMin: Ref<number | null>
  spargeHeatAtMin: Ref<number | null>
  boilElapsedSec: Ref<number | null>
  boilTime: Ref<number>
  boilAdditions: Ref<BoilAddition[]>
  additionDue: (time: number | null) => boolean
}

export function useBrewDayAlarms(batch: BrewDayBatchSource, state: BrewDayState, schedule: BrewDaySchedule) {
  const { relayBrewAlarm } = useNotifications()
  const alarm = useBrewAlarm()
  const toast = (
    useNuxtApp() as unknown as {
      $toast?: { info: (m: string, o?: { title?: string; duration?: number }) => void }
    }
  ).$toast

  /**
   * Keep the alarm audible across a reload (review round 2 on #324).
   *
   * `alarm.arm()` runs from the Start buttons, but those are hidden while a
   * timer runs -- so a brewer who reloads the page, gets a discarded tab back
   * from Android, or navigates away and returns mid-boil has no way to press
   * one again. Without this watcher the AudioContext is never created on that
   * load and **every remaining addition and the flame-out are silent**, with
   * nothing on screen to say so.
   *
   * So whenever a timer is running, the next tap or keypress anywhere unlocks
   * audio; the listener then removes itself. `immediate` matters: the common
   * case is a page that loads with a timer already going.
   */
  const aTimerIsRunning = computed(() => Boolean(state.mashStartedAt || state.boilStartedAt))
  watch(aTimerIsRunning, (running) => alarm.listenForGesture(running), {
    immediate: true,
  })

  /**
   * Show the "sound is off" cue only when it is both true and actionable.
   *
   * `audioSupported` is the "actionable" half: on a browser with no
   * `AudioContext` at all, no number of taps will ever produce a tone, so the
   * cue would be telling the brewer to do something that cannot work. The toast
   * is the promise that holds there.
   */
  const soundIsOff = computed(
    () => aTimerIsRunning.value && alarm.audioSupported && !alarm.audioReady.value
  )

  /**
   * Fire `key` once on this device, for this run of its timer.
   *
   * `overdueMin` is how long ago the event was due. An alarm past
   * `ALARM_STALE_AFTER_MIN` makes no sound, shows no toast and is not relayed.
   * It is not recorded as fired either: looking at an old batch writes nothing,
   * and resetting the timer re-arms it exactly as before.
   */
  function fireAlarmOnce(key: string, title: string, body: string, overdueMin: number): void {
    if (overdueMin > (state.alarmsFired[key] ? RUNG_ELSEWHERE_MIN : ALARM_STALE_AFTER_MIN)) return
    const id = batch()?.id ?? ''
    // Other minutes for the sparge kettle are a reminder of their own.
    const run = key === 'mash:sparge-heat' ? `${startOf(key)} ${state.spargeHeatMinutes}` : `${startOf(key)}`
    if (hasRung(id, key, run)) return
    noteRung(id, key, run)
    state.alarmsFired[key] = true
    alarm.fire(key, title, body)
    // The sound needs a gesture and the notification needs permission; the
    // visible cue needs neither, so it is the one that always happens. It is
    // sticky-ish (15s) because a brewer glancing over from the kettle has to be
    // able to catch up with what they just heard.
    toast?.info(body, { title, duration: 15_000 })
    relayAlarm(key, title, body)
  }

  /** When the timer an alarm belongs to was started. */
  const startOf = (key: string) => (key.startsWith('mash:') ? state.mashStartedAt : state.boilStartedAt)

  /**
   * Pass the alarm on to the brewer's phone through their own ntfy server, if
   * they set one up in Settings → Notifications. The backend decides whether
   * to send (not configured, event switched off) and sends each alarm once per
   * timer run, so two tabs or a reload cannot double it; `run` is the timer's
   * start time, so a reset-and-restart is a new run and is told again.
   *
   * The server works out the same alarms by itself (#213), for a page that is
   * asleep or closed. Whichever is first sends it. So a change to when an alarm
   * rings, or to its words, belongs in `modules/brew_day_alarms.py` too:
   * `brew_day_alarms_contract.json` holds the two together.
   * Fire-and-forget: the browser alarm above has already happened, and nothing
   * here may delay or break it.
   */
  function relayAlarm(key: string, title: string, body: string): void {
    const id = batch()?.id
    if (!id) return
    relayBrewAlarm(id, { key, title, body, run: startOf(key) }).catch(() => {
      /* no ntfy, refused, or offline: the browser alarm already rang */
    })
  }

  /** Forget that a device told the brewer about one timer: it is reset. */
  function rearmAlarms(prefix: string): void {
    for (const key of Object.keys(state.alarmsFired)) {
      if (key.startsWith(prefix)) delete state.alarmsFired[key]
    }
  }

  // Once the wort boils, nobody mashes out.
  const mashing = computed(() => Boolean(state.mashStartedAt && !state.boilStartedAt))
  const { now, mashElapsedMin, plannedMashEndMin, spargeHeatAtMin, boilElapsedSec, boilTime, boilAdditions, additionDue } =
    schedule
  watch(now, () => {
    // Sparge water: a separate kettle needs a head start, counted back from the
    // planned end of the mash (holds + ramps), so the water is hot when the
    // basket comes out (before this, nothing said to switch it on).
    if (
      mashing.value &&
      spargeHeatAtMin.value != null &&
      (mashElapsedMin.value ?? 0) >= spargeHeatAtMin.value
    ) {
      fireAlarmOnce(
        'mash:sparge-heat',
        tx('Start heating sparge water'),
        tx('Sparge in about {0} min — switch on the sparge kettle now.', [decimalMark(Number(state.spargeHeatMinutes))]),
        (mashElapsedMin.value ?? 0) - spargeHeatAtMin.value
      )
    }

    // Mash: the rests and the ramps between them, as the timer runs through both.
    if (
      mashing.value &&
      plannedMashEndMin.value !== null &&
      plannedMashEndMin.value > 0 &&
      (mashElapsedMin.value ?? 0) >= plannedMashEndMin.value
    ) {
      fireAlarmOnce(
        'mash:complete',
        tx('Mash complete'),
        tx('{0} min reached — time to mash out.', [Math.round(plannedMashEndMin.value)]),
        (mashElapsedMin.value ?? 0) - plannedMashEndMin.value
      )
    }

    if (state.boilStartedAt) {
      const boilMin = (boilElapsedSec.value ?? 0) / 60
      // Each addition, at its own add-point. Same rule the row highlight uses,
      // so what you hear and what you see can never disagree.
      for (const addition of boilAdditions.value) {
        if (addition.time === null || !additionDue(addition.time) || state.boilAdditionsDone[addition.key]) continue
        fireAlarmOnce(
          `boil:${addition.key}`,
          tx('Add {0}', [addition.name]),
          tx('{0}, at {1} min remaining.', [addition.amount, decimalMark(addition.time)]),
          boilMin - (boilTime.value - addition.time)
        )
      }
      // The boil itself.
      if (boilTime.value > 0 && (boilElapsedSec.value ?? 0) >= boilTime.value * 60) {
        fireAlarmOnce(
          'boil:complete',
          tx('Boil complete'),
          tx('{0} min reached — flame out.', [decimalMark(boilTime.value)]),
          boilMin - boilTime.value
        )
      }
    }
  })

  return { alarm, soundIsOff, rearmAlarms }
}
