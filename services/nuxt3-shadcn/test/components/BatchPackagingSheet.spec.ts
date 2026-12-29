/**
 * The packaging sheet (T7b2, GitHub #400).
 *
 * These go through the real request path rather than mocking the component's
 * own layer: the real `createAuthFetch` from `lib/authFetch.ts` -- the wrapper
 * `plugins/auth.client.ts` installs -- sits in front of a stubbed network
 * boundary, and the real `useApi`/`useBatches` run on top of it. So what is
 * asserted is the body that actually goes to `POST /batches/{id}/package` and
 * the sentence that actually reaches the brewer, not an intention.
 *
 * Four things here are worth a test because each one is a bug that has
 * already happened somewhere in this app:
 *
 *  1. **Pre-fill.** The endpoint assigns all fourteen packaging columns from
 *     the request, so a field the sheet does not send is stored as null. Live
 *     batch 4 carries a backfilled record; a blank sheet would erase it.
 *  2. **The branch switch.** Only the chosen branch's fields are sent, so a
 *     keg pressure never ends up stored against a bottled batch.
 *  3. **The stale-reply guard.** Overlapping live-CO2 requests must not let an
 *     older answer overwrite a newer one.
 *  4. **A refusal keeps the sheet open** with the input kept and the server's
 *     own sentence on screen, rather than "[object Object]".
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createAuthFetch } from '@/lib/authFetch'
import BatchPackagingSheet from '@/components/batch/BatchPackagingSheet.vue'
import { specGlobals } from '../utils/specGlobals'


interface Recorded {
  url: string
  method: string
  body: Record<string, any> | null
}

/** A batch in conditioning with nothing recorded about its packaging. */
const BLANK_BATCH = { id: 11, status: 'conditioning' }

/**
 * A batch as the 0065 backfill leaves it: a bottling date from an old
 * Brewfather import, priming, an imported ABV, and no package type. Opening a
 * blank sheet on this and saving would wipe all three.
 */
const BACKFILLED_BATCH = {
  id: 4,
  status: 'conditioning',
  packaging_date: '2021-12-27',
  package_type: null as string | null,
  carbonation_method: 'priming',
  measured_abv: 5.6,
  priming_sugar_type: null as string | null,
  priming_sugar_g: null as number | null,
  priming_temp_c: null as number | null,
  priming_pressure_psi: null as number | null,
}

const PACKAGE_DEFAULTS = {
  ready_to_drink_days: { forced: 7, priming: 14, none: null as number | null },
}

/**
 * A stubbed network boundary that answers by URL, so the sheet's three
 * different calls (defaults, the live CO2 inverse, the save) can each be
 * given an answer without depending on call order.
 */
function installFetch(
  handler: (recorded: Recorded) => { status: number; body?: unknown }
) {
  const recorded: Recorded[] = []

  const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const entry: Recorded = {
      url: typeof input === 'string' ? input : String(input),
      method: (init.method || 'GET').toUpperCase(),
      body: init.body ? JSON.parse(init.body as string) : null,
    }
    recorded.push(entry)
    const r = handler(entry)
    return {
      ok: r.status >= 200 && r.status < 300,
      status: r.status,
      statusText: r.status >= 400 ? 'Error' : 'OK',
      json: async () => r.body ?? {},
    } as unknown as Response
  })

  vi.stubGlobal(
    'fetch',
    createAuthFetch({
      baseFetch: baseFetch as unknown as typeof fetch,
      apiBase: '/api',
      onUnauthorized: vi.fn(),
    })
  )

  return recorded
}

/** The default handler: defaults and both inverse calculators answer. */
const defaultHandler = (r: Recorded) => {
  if (r.url.includes('/batches/package-defaults')) {
    return { status: 200, body: PACKAGE_DEFAULTS }
  }
  if (r.url.includes('co2-volumes-from-priming')) {
    return { status: 200, body: { co2_volumes: 2.41 } }
  }
  if (r.url.includes('co2-volumes-from-pressure')) {
    return { status: 200, body: { co2_volumes: 2.4 } }
  }
  if (r.url.includes('/package')) {
    return {
      status: 200,
      body: {
        batch: { id: 11, status: 'packaging' },
        warnings: [] as unknown[],
        co2_volumes: 2.41,
        suggested_ready_to_drink_date: '2026-11-04',
      },
    }
  }
  return { status: 200, body: {} }
}

const mountOptions = (batch: any, extra: Record<string, unknown> = {}) => ({
  props: { open: true, batch, ...extra },
  global: {
    stubs: {
      // Radix portals its content to document.body, where `wrapper.find`
      // cannot see it. These keep the sheet's own markup -- the inputs, the
      // branch, the sticky action bar -- inline and findable.
      AlertDialog: { template: '<div><slot /></div>' },
      AlertDialogContent: {
        template: '<div data-testid="packaging-sheet"><slot /></div>',
      },
      AlertDialogHeader: { template: '<div><slot /></div>' },
      AlertDialogTitle: { template: '<h2><slot /></h2>' },
      AlertDialogDescription: { template: '<p><slot /></p>' },
      AlertDialogFooter: {
        template: '<div data-testid="packaging-actions"><slot /></div>',
      },
      Icon: true,
    },
  },
})

async function mountSheet(
  held: { current?: VueWrapper },
  batch: any = BLANK_BATCH,
  extra: Record<string, unknown> = {}
) {
  const wrapper = mount(BatchPackagingSheet, mountOptions(batch, extra))
  held.current = wrapper
  await flushPromises()
  return wrapper
}

const pkgCalls = (recorded: Recorded[]) =>
  recorded.filter((r) => r.url.includes('/package') && r.method === 'POST')
const co2Calls = (recorded: Recorded[]) =>
  recorded.filter((r) => r.url.includes('co2-volumes-from'))

/** Let the 300 ms CO2 debounce fire and its reply land. */
async function settleCo2() {
  await vi.advanceTimersByTimeAsync(350)
  await flushPromises()
}

describe('BatchPackagingSheet (GitHub #400)', () => {
  const held: { current?: VueWrapper } = {}

  beforeEach(() => {
    vi.useFakeTimers()
    specGlobals.clearNuxtState?.()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (path: string) =>
        path.startsWith('/api') ? path.slice(4) : path,
      buildUrl: (path: string) => `/api${path}`,
      checkHealth: vi.fn().mockResolvedValue(true),
      logConfig: vi.fn(),
    }))
  })

  afterEach(() => {
    held.current?.unmount()
    held.current = undefined
    vi.useRealTimers()
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  it('opens with the two required fields and a sticky action bar', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    expect(wrapper.find('#pkg-date').exists()).toBe(true)
    expect(wrapper.find('#pkg-type').exists()).toBe(true)

    // Reachable at any scroll position: the bar is sticky inside the sheet's
    // own scroll container, which is the device form's failure this avoids.
    const bar = wrapper.find('[data-testid="packaging-actions"]')
    expect(bar.exists()).toBe(true)
    expect(bar.text()).toContain('Cancel')
    expect(bar.text()).toContain('Save packaging')
  })

  it('says it moves the batch into conditioning, from the fermentation page', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, { id: 11, status: 'fermenting' })
    expect(wrapper.find('h2').text()).toBe('Keg or bottle it')
    expect(wrapper.find('[data-testid="packaging-sheet-description"]').text()).toContain(
      'moves the batch into conditioning'
    )
  })

  it('records only, with the prompt\'s choice filled in (2.3.0)', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, BLANK_BATCH, { recordOnly: true, preset: 'bottles' })
    expect(wrapper.find('h2').text()).toBe('How did you package it?')
    expect(wrapper.find('[data-testid="packaging-sheet-description"]').text()).toContain(
      'stays in conditioning'
    )
    expect((wrapper.find('#pkg-type').element as HTMLSelectElement).value).toBe('bottles')
    expect(wrapper.find('[data-testid="packaging-priming-branch"]').exists()).toBe(true)
  })

  it('shows a numeric keypad field for every measurement', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    await flushPromises()

    // Gravity, volume, mass, pressure and temperature all get
    // inputmode="decimal" so the phone shows a numeric keypad (design 5).
    for (const id of [
      '#pkg-volume',
      '#pkg-og',
      '#pkg-fg',
      '#pkg-abv',
      '#pkg-sugar-g',
      '#pkg-priming-temp',
    ]) {
      const input = wrapper.find(id)
      expect(input.exists(), id).toBe(true)
      expect(input.attributes('inputmode'), id).toBe('decimal')
    }
    // Dates get the native picker.
    expect(wrapper.find('#pkg-date').attributes('type')).toBe('date')
    expect(wrapper.find('#pkg-ready-date').attributes('type')).toBe('date')
  })

  it('shows one carbonation branch at a time', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    // Nothing chosen yet: neither branch is on screen.
    expect(wrapper.find('[data-testid="packaging-priming-branch"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="packaging-forced-branch"]').exists()).toBe(false)

    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    expect(wrapper.find('[data-testid="packaging-priming-branch"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="packaging-forced-branch"]').exists()).toBe(false)

    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    expect(wrapper.find('[data-testid="packaging-priming-branch"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="packaging-forced-branch"]').exists()).toBe(true)

    // "Not carbonated" has no inputs and no CO2 line to compute.
    await wrapper.find('[data-testid="packaging-method-none"]').trigger('click')
    expect(wrapper.find('[data-testid="packaging-priming-branch"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="packaging-forced-branch"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="packaging-co2"]').exists()).toBe(false)
  })

  it('says what priming would do to a cider, from the batch, and nothing for a beer', async () => {
    installFetch(defaultHandler)
    const sentence = 'This cider was stabilised: priming sugar will not carbonate it.'
    const cider = await mountSheet(held, {
      id: 11, status: 'fermenting', beverage_type: 'cider', finishing: { priming_warning: sentence },
    })
    const warning = () => cider.find('[data-testid="packaging-priming-warning"]')

    expect(warning().exists()).toBe(false)
    await cider.find('[data-testid="packaging-method-priming"]').trigger('click')
    expect(warning().text()).toBe(sentence)
    await cider.find('[data-testid="packaging-method-forced"]').trigger('click')
    expect(warning().exists()).toBe(false)
    cider.unmount()

    const beer = await mountSheet(held, { id: 11, status: 'fermenting', finishing: null })
    await beer.find('[data-testid="packaging-method-priming"]').trigger('click')
    expect(beer.find('[data-testid="packaging-priming-warning"]').exists()).toBe(false)
  })

  // ── The save's warnings, before it (#248) ─────────────────────────────────

  const FALLING =
    'The gravity is still falling: from 1.016 to 1.012 in the last few days. If you package it now, bottles can burst and a keg builds up pressure. Wait until two readings, two or three days apart, are the same.'
  const TOO_MUCH =
    'This comes to about 5.0 volumes of CO2. Ordinary beer bottles are made for about 3.5 at most, and above that they can burst. Check what your bottles are made for.'
  const checkCalls = (recorded: Recorded[]) =>
    recorded.filter((r) => r.url.endsWith('/packaging-check'))
  const checking = (answer: (body: Record<string, any>) => unknown) => (r: Recorded) =>
    r.url.endsWith('/packaging-check')
      ? { status: 200, body: answer(r.body ?? {}) }
      : defaultHandler(r)

  it('warns about a gravity that still falls as it opens, and saves all the same', async () => {
    const recorded = installFetch(checking(() => ({ fermentation_warning: FALLING })))
    const wrapper = await mountSheet(held, { id: 11, status: 'fermenting' })
    await settleCo2()

    const warning = wrapper.find('[data-testid="packaging-fermentation-warning"]')
    expect(warning.text()).toBe(FALLING)
    expect(warning.attributes('role')).toBe('alert')
    expect(checkCalls(recorded)[0].url).toContain('/batches/11/packaging-check')

    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()
    expect(pkgCalls(recorded)).toHaveLength(1)
  })

  it('warns about too much CO2 beside the figure, from what is in the boxes', async () => {
    const recorded = installFetch(
      checking((body) => ({ carbonation_warning: body.priming_sugar_g > 200 ? TOO_MUCH : null }))
    )
    const wrapper = await mountSheet(held)
    const warning = () => wrapper.find('[data-testid="packaging-carbonation-warning"]')
    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    await wrapper.find('#pkg-sugar-g').setValue('300')
    await settleCo2()
    expect(warning().text()).toBe(TOO_MUCH)
    expect(checkCalls(recorded).pop()!.body).toMatchObject({
      carbonation_method: 'priming',
      priming_sugar_g: 300,
    })

    await wrapper.find('#pkg-sugar-g').setValue('111')
    await settleCo2()
    expect(warning().exists()).toBe(false)
  })

  it('says nothing of its own when the check cannot be asked', async () => {
    installFetch((r) =>
      r.url.endsWith('/packaging-check')
        ? { status: 500, body: { detail: 'down' } }
        : defaultHandler(r)
    )
    const wrapper = await mountSheet(held)
    await settleCo2()
    expect(wrapper.findAll('[role="alert"]')).toHaveLength(0)
    expect(wrapper.text()).not.toContain('down')
  })

  it('shows the live CO2 figure the backend derives, not one of its own', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await wrapper.find('#pkg-psi').setValue('10.8')
    await wrapper.find('#pkg-keg-temp').setValue('4')
    await settleCo2()

    const calls = co2Calls(recorded)
    expect(calls.length).toBeGreaterThan(0)
    expect(calls[calls.length - 1].body).toEqual({ psi: 10.8, temp_c: 4 })
    expect(wrapper.find('[data-testid="packaging-co2"]').text()).toContain('2.40')
  })

  it('asks for the priming inverse in litres, grams and Celsius', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    await wrapper.find('#pkg-volume').setValue('19')
    await wrapper.find('#pkg-sugar-g').setValue('111')
    await wrapper.find('#pkg-priming-temp').setValue('20')
    await settleCo2()

    const calls = co2Calls(recorded)
    expect(calls[calls.length - 1].body).toEqual({
      volume_l: 19,
      sugar_g: 111,
      temp_c: 20,
      pressure_psi: 0,
      sugar_type: 'table',
    })
    expect(wrapper.find('[data-testid="packaging-co2"]').text()).toContain('2.41')
  })

  it('does not ask for a CO2 figure while the branch is incomplete', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    await wrapper.find('#pkg-volume').setValue('19')
    // No sugar amount and no temperature yet: nothing to ask.
    await settleCo2()

    expect(co2Calls(recorded)).toHaveLength(0)
    expect(wrapper.find('[data-testid="packaging-co2"]').text()).toContain(
      'Fill in the fields above'
    )
  })

  /**
   * The stale-reply guard.
   *
   * Two CO2 requests are put in flight and answered out of order: the one for
   * 10.8 psi replies *after* the one for 26.1 psi. The line has to keep the
   * newer answer.
   */
  it('keeps the newest CO2 answer when replies arrive out of order', async () => {
    const releases: Array<() => void> = []
    const answers = [2.4, 3.84]
    let call = 0

    const baseFetch = vi.fn(async (input: unknown, _init: RequestInit = {}) => {
      const url = typeof input === 'string' ? input : String(input)
      // The save's warnings are not what these are about.
      if (url.endsWith('/packaging-check')) {
        return { ok: true, status: 200, json: async () => ({}) } as unknown as Response
      }
      // The defaults, and the batch as it is by now: only the CO2 line is held.
      if (url.includes('/batches/')) {
        return {
          ok: true,
          status: 200,
          json: async () => PACKAGE_DEFAULTS,
        } as unknown as Response
      }
      const index = call++
      await new Promise<void>((resolve) => releases.push(resolve))
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => ({ co2_volumes: answers[index] }),
      } as unknown as Response
    })
    vi.stubGlobal(
      'fetch',
      createAuthFetch({
        baseFetch: baseFetch as unknown as typeof fetch,
        apiBase: '/api',
        onUnauthorized: vi.fn(),
      })
    )

    const wrapper = await mountSheet(held)
    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await wrapper.find('#pkg-keg-temp').setValue('4')
    await wrapper.find('#pkg-psi').setValue('10.8')
    await settleCo2()

    // The first request is out and unanswered; type the second one.
    await wrapper.find('#pkg-psi').setValue('26.1')
    await vi.advanceTimersByTimeAsync(350)

    expect(releases).toHaveLength(2)
    // Answer the newer one first, then the older one.
    releases[1]()
    await flushPromises()
    expect(wrapper.find('[data-testid="packaging-co2"]').text()).toContain('3.84')

    releases[0]()
    await flushPromises()
    // Still 3.84: the late answer for 10.8 psi was discarded, not rendered.
    const line = wrapper.find('[data-testid="packaging-co2"]').text()
    expect(line).toContain('3.84')
    expect(line).not.toContain('2.40')
  })

  it('keeps the line dimmed while a newer CO2 request is still out', async () => {
    // A review point. The guard above orders the *answers*; this is
    // about the loading state. Replies can arrive in order while requests
    // overlap, and clearing the dimming on the first of two made the line look
    // settled a moment before it changed again.
    const releases: Array<() => void> = []
    const answers = [2.4, 3.84]
    let call = 0

    const baseFetch = vi.fn(async (input: unknown) => {
      const url = typeof input === 'string' ? input : String(input)
      // The save's warnings are not what these are about.
      if (url.endsWith('/packaging-check')) {
        return { ok: true, status: 200, json: async () => ({}) } as unknown as Response
      }
      // The defaults, and the batch as it is by now: only the CO2 line is held.
      if (url.includes('/batches/')) {
        return {
          ok: true,
          status: 200,
          json: async () => PACKAGE_DEFAULTS,
        } as unknown as Response
      }
      const index = call++
      await new Promise<void>((resolve) => releases.push(resolve))
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => ({ co2_volumes: answers[index] }),
      } as unknown as Response
    })
    vi.stubGlobal(
      'fetch',
      createAuthFetch({
        baseFetch: baseFetch as unknown as typeof fetch,
        apiBase: '/api',
        onUnauthorized: vi.fn(),
      })
    )

    const wrapper = await mountSheet(held)
    const figure = () =>
      wrapper.find('[data-testid="packaging-co2"] .text-3xl')

    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await wrapper.find('#pkg-keg-temp').setValue('4')
    await wrapper.find('#pkg-psi').setValue('10.8')
    await settleCo2()
    expect(figure().classes()).toContain('opacity-50')

    // A second request goes out before the first is answered.
    await wrapper.find('#pkg-psi').setValue('26.1')
    await vi.advanceTimersByTimeAsync(350)
    expect(releases).toHaveLength(2)

    // The older one answers first, in order. Its figure is applied -- it is
    // the newest answer so far -- but the panel is not settled.
    releases[0]()
    await flushPromises()
    expect(figure().text()).toContain('2.40')
    expect(figure().classes()).toContain('opacity-50')

    releases[1]()
    await flushPromises()
    expect(figure().text()).toContain('3.84')
    expect(figure().classes()).not.toContain('opacity-50')
  })

  it('sends no target carbonation for a beer that was not carbonated', async () => {
    // A review point. The input is hidden for "Not carbonated", so
    // what was being sent was a leftover from a branch the brewer had tried
    // and moved away from -- a target carbonation stored against a still beer.
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('#pkg-type').setValue('bottles')
    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    await wrapper.find('#pkg-target-co2').setValue('2.4')
    await wrapper.find('[data-testid="packaging-method-none"]').trigger('click')
    await settleCo2()

    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()

    const body = pkgCalls(recorded)[0].body!
    expect(body.carbonation_method).toBe('none')
    expect(body.target_co2_volumes).toBeNull()
  })

  it('still sends the target for a carbonated beer', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('#pkg-type').setValue('keg')
    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await wrapper.find('#pkg-target-co2').setValue('2.4')
    await wrapper.find('#pkg-psi').setValue('10.8')
    await wrapper.find('#pkg-keg-temp').setValue('4')
    await settleCo2()

    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()

    expect(pkgCalls(recorded)[0].body!.target_co2_volumes).toBe(2.4)
  })

  it('sends only the chosen branch, so the other cannot be stored', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    // Fill in the forced branch, then change your mind and prime instead.
    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await wrapper.find('#pkg-psi').setValue('10.8')
    await wrapper.find('#pkg-keg-temp').setValue('4')
    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    await wrapper.find('#pkg-sugar-g').setValue('111')
    await wrapper.find('#pkg-priming-temp').setValue('20')
    await wrapper.find('#pkg-type').setValue('bottles')
    await wrapper.find('#pkg-volume').setValue('19')
    await settleCo2()

    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()

    const saved = pkgCalls(recorded)
    expect(saved).toHaveLength(1)
    expect(saved[0].body).toMatchObject({
      package_type: 'bottles',
      packaged_volume_l: 19,
      carbonation_method: 'priming',
      priming_sugar_type: 'table',
      priming_sugar_g: 111,
      priming_temp_c: 20,
    })
    // The keg pressure was typed in and then abandoned; storing it would make
    // the packaged card show a carbonation this beer never had.
    expect(saved[0].body!.carb_pressure_psi).toBeNull()
    expect(saved[0].body!.carb_temp_c).toBeNull()
  })

  describe('the kegs, one by one', () => {
    it('sends no kegs and the typed volume while none are listed', async () => {
      const recorded = installFetch(defaultHandler)
      const wrapper = await mountSheet(held)
      await wrapper.find('#pkg-type').setValue('keg')
      await wrapper.find('#pkg-volume').setValue('18.5')
      await wrapper.find('[data-testid="packaging-save"]').trigger('click')
      await flushPromises()
      expect(pkgCalls(recorded)[0].body).toMatchObject({ packaged_volume_l: 18.5, kegs: [] })
    })

    it('adds three kegs, shows their sum as the volume and saves them', async () => {
      const recorded = installFetch(defaultHandler)
      const wrapper = await mountSheet(held)
      await wrapper.find('#pkg-type').setValue('keg')
      const add = wrapper.find('[data-testid="pkg-keg-add"]')
      await add.trigger('click')
      await add.trigger('click')
      await add.trigger('click')
      await wrapper.find('[data-testid="pkg-keg-fill-2-0.5"]').trigger('click')
      await flushPromises()

      const volume = wrapper.find('#pkg-volume')
      expect((volume.element as HTMLInputElement).value).toBe('47.5')
      expect(volume.attributes('readonly')).toBeDefined()

      await wrapper.find('[data-testid="packaging-save"]').trigger('click')
      await flushPromises()
      expect(pkgCalls(recorded)[0].body).toMatchObject({
        package_type: 'keg',
        packaged_volume_l: 47.5,
        kegs: [
          { label: null, size_l: 19, volume_l: 19 },
          { label: null, size_l: 19, volume_l: 19 },
          { label: null, size_l: 19, volume_l: 9.5 },
        ],
      })
    })

    it('reopens a saved record with its kegs, and hands the volume back when they go', async () => {
      installFetch(defaultHandler)
      const wrapper = await mountSheet(held, {
        id: 12,
        status: 'conditioning',
        package_type: 'keg',
        packaging_date: '2026-11-02',
        packaged_volume_l: 25,
        kegs: [
          { id: 1, position: 1, label: null, size_l: 19, volume_l: 19 },
          { id: 2, position: 2, label: 'Small keg', size_l: 9.5, volume_l: 6 },
        ],
      })
      expect(wrapper.find('[data-testid="pkg-kegs-total"]').text()).toBe('2 kegs, 25 L')
      expect((wrapper.find('[data-testid="pkg-keg-label-1"]').element as HTMLInputElement).value).toBe(
        'Small keg'
      )
      expect((wrapper.find('#pkg-keg-volume-1').element as HTMLInputElement).value).toBe('6')

      await wrapper.find('[data-testid="pkg-keg-remove-1"]').trigger('click')
      await flushPromises()
      expect((wrapper.find('#pkg-volume').element as HTMLInputElement).value).toBe('19')
      await wrapper.find('[data-testid="pkg-keg-remove-0"]').trigger('click')
      await flushPromises()
      // No kegs left: the figure stays, and is his to type again.
      const volume = wrapper.find('#pkg-volume')
      expect((volume.element as HTMLInputElement).value).toBe('19')
      expect(volume.attributes('readonly')).toBeUndefined()
    })

    it('does not send the kegs of a record changed to bottles', async () => {
      const recorded = installFetch(defaultHandler)
      const wrapper = await mountSheet(held, {
        id: 12,
        status: 'conditioning',
        package_type: 'keg',
        packaging_date: '2026-11-02',
        packaged_volume_l: 19,
        kegs: [{ id: 1, position: 1, label: null, size_l: 19, volume_l: 19 }],
      })
      await wrapper.find('#pkg-type').setValue('bottles')
      expect(wrapper.find('[data-testid="pkg-kegs"]').exists()).toBe(false)
      await wrapper.find('[data-testid="packaging-save"]').trigger('click')
      await flushPromises()
      expect(pkgCalls(recorded)[0].body).toMatchObject({ package_type: 'bottles', kegs: [] })
    })
  })

  it('sends empty measurements as null, never as 0', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('#pkg-type').setValue('keg')
    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()

    const body = pkgCalls(recorded)[0].body!
    for (const field of [
      'packaged_volume_l',
      'measured_og',
      'measured_fg',
      'measured_abv',
      'target_co2_volumes',
    ]) {
      expect(body[field], field).toBeNull()
    }
    // A batch with no measured FG did not finish at 1.000.
    expect(Object.values(body)).not.toContain(0)
  })

  it('pre-fills from a backfilled record instead of blanking it', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, BACKFILLED_BATCH)

    // What 0065 wrote for the batch is on screen, not an empty form.
    expect((wrapper.find('#pkg-date').element as HTMLInputElement).value).toBe(
      '2021-12-27'
    )
    expect((wrapper.find('#pkg-abv').element as HTMLInputElement).value).toBe('5.6')
    expect(wrapper.find('[data-testid="packaging-priming-branch"]').exists()).toBe(true)

    // And saving keeps them: the endpoint assigns all fourteen columns from
    // the request, so anything the sheet failed to send would be erased.
    await wrapper.find('#pkg-type').setValue('bottles')
    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()

    expect(pkgCalls(recorded)[0].body).toMatchObject({
      packaging_date: '2021-12-27',
      measured_abv: 5.6,
      carbonation_method: 'priming',
      package_type: 'bottles',
    })
  })

  // The sheet sent the old ABV back with the corrected FG, so it stayed (#225).
  it.each([
    ['worked out by HoppyBrew', 5.250000000000004, true, '', null],
    ['typed', 5.3, false, '5.3', 5.3],
    ['imported', 5.6437, false, '5.64', 5.6437],
  ])('an FG is corrected: an ABV that was %s', async (_, stored, workedOut, box, sent) => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, {
      ...BACKFILLED_BATCH,
      package_type: 'bottles',
      measured_og: 1.05,
      measured_fg: 1.01,
      measured_abv: stored,
      measured_abv_worked_out: workedOut,
    })
    expect((wrapper.find('#pkg-abv').element as HTMLInputElement).value).toBe(box)

    await wrapper.find('#pkg-fg').setValue('1.005')
    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()
    expect(pkgCalls(recorded)[0]!.body).toMatchObject({ measured_fg: 1.005, measured_abv: sent })
  })

  it('suggests a ready-to-drink date from the backend offsets', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('#pkg-date').setValue('2026-10-21')
    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await flushPromises()
    // forced: 7 days.
    expect(
      (wrapper.find('#pkg-ready-date').element as HTMLInputElement).value
    ).toBe('2026-10-28')

    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    await flushPromises()
    // priming: 14 days. The suggestion follows the method until he edits it.
    expect(
      (wrapper.find('#pkg-ready-date').element as HTMLInputElement).value
    ).toBe('2026-11-04')

    // Not carbonated has no wait, so the suggestion before it goes (#175).
    await wrapper.find('[data-testid="packaging-method-none"]').trigger('click')
    await flushPromises()
    expect((wrapper.find('#pkg-ready-date').element as HTMLInputElement).value).toBe('')

    // Once edited, it is his: changing the method no longer overwrites it.
    await wrapper.find('#pkg-ready-date').setValue('2026-12-24')
    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await flushPromises()
    expect(
      (wrapper.find('#pkg-ready-date').element as HTMLInputElement).value
    ).toBe('2026-12-24')
  })

  it('leaves the ready date empty on a record that was saved without one (#285)', async () => {
    installFetch(defaultHandler)
    const record = {
      ...BLANK_BATCH, packaging_date: '2026-10-28', package_type: 'bottles', carbonation_method: 'priming',
    }
    const wrapper = await mountSheet(held, record)
    await flushPromises()
    const shown = () => (wrapper.find('#pkg-ready-date').element as HTMLInputElement).value
    expect(shown()).toBe('')
    await wrapper.find('#pkg-date').setValue('2026-10-29')
    await flushPromises()
    expect(shown()).toBe('')
  })

  it.each([
    ['the suggested one follows', '2026-11-04', '2026-11-01'],
    ['one he chose stays', '2026-11-20', '2026-11-20'],
  ])('corrects the packaging date of a record; the ready date: %s (#243)', async (_what, ready, after) => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, {
      ...BLANK_BATCH, packaging_date: '2026-10-21', package_type: 'bottles',
      carbonation_method: 'priming', ready_to_drink_date: ready,
    })
    const shown = () => (wrapper.find('#pkg-ready-date').element as HTMLInputElement).value
    await flushPromises()
    expect(shown()).toBe(ready)
    await wrapper.find('#pkg-date').setValue('2026-10-18')
    await flushPromises()
    expect(shown()).toBe(after)
  })

  it('keeps the sheet open with the input and the server sentence on a refusal', async () => {
    const recorded = installFetch((r) => {
      if (r.url.includes('/package') && r.method === 'POST') {
        return {
          status: 422,
          body: {
            detail: [
              {
                loc: ['body', 'package_type'],
                msg: "Input should be 'keg', 'bottles' or 'both'",
                type: 'literal_error',
              },
            ],
          },
        }
      }
      return defaultHandler(r)
    })
    const wrapper = await mountSheet(held)

    // Saving with nothing chosen for "Packaged into" is the refusal the
    // server owns: one definition of what is required, in the schema.
    await wrapper.find('#pkg-volume').setValue('19')
    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()

    expect(pkgCalls(recorded)).toHaveLength(1)
    const error = wrapper.find('[data-testid="packaging-error"]')
    expect(error.exists()).toBe(true)
    expect(error.text()).toContain('Choose one of these: keg, bottles, both.')
    expect(error.text()).not.toContain('[object Object]')

    // The sheet is still open and still holds what was typed.
    expect(wrapper.emitted('update:open')).toBeUndefined()
    expect(wrapper.emitted('packaged')).toBeUndefined()
    expect((wrapper.find('#pkg-volume').element as HTMLInputElement).value).toBe('19')
  })

  it('reports the server soft warnings rather than swallowing them', async () => {
    const warnings = [
      'No measured FG was recorded, so the final ABV could not be computed.',
    ]
    installFetch((r) => {
      if (r.url.includes('/package') && r.method === 'POST') {
        return {
          status: 200,
          body: {
            batch: { id: 11, status: 'packaging' },
            warnings,
            co2_volumes: null,
            suggested_ready_to_drink_date: null,
          },
        }
      }
      return defaultHandler(r)
    })

    const wrapper = await mountSheet(held)
    // The real toast store is in use, so watch what it is handed.
    const { useToast } = await import('@/composables/useToast')
    const toast = useToast()
    const warned = vi.spyOn(toast, 'warning')

    await wrapper.find('#pkg-type').setValue('keg')
    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()

    expect(warned.mock.calls.map((call) => call[0])).toEqual(warnings)
    expect(wrapper.emitted('packaged')).toHaveLength(1)
    expect(wrapper.emitted('update:open')?.[0]).toEqual([false])
  })

  describe('closing and reopening mid-request (#587)', () => {
    /** A keg already recorded at 10.8 psi and 4 C: the sheet asks on open. */
    const KEGGED_BATCH = {
      id: 12,
      status: 'conditioning',
      package_type: 'keg',
      carbonation_method: 'forced',
      carb_pressure_psi: 10.8,
      carb_temp_c: 4,
    }

    /**
     * Every CO2 request is held until its `releases[i]()` is called, and is
     * then answered with `answers[i]`.
     */
    function installHeldFetch(answers: number[]) {
      const releases: Array<() => void> = []
      let call = 0
      const baseFetch = vi.fn(async (input: RequestInfo | URL) => {
        const url = typeof input === 'string' ? input : String(input)
        // The save's warnings are not what these are about.
        if (url.endsWith('/packaging-check')) {
          return { ok: true, status: 200, json: async () => ({}) } as unknown as Response
        }
        // The defaults, and the batch as it is by now: only the CO2 line is held.
      if (url.includes('/batches/')) {
          return {
            ok: true,
            status: 200,
            json: async () => PACKAGE_DEFAULTS,
          } as unknown as Response
        }
        const index = call++
        await new Promise<void>((resolve) => releases.push(resolve))
        return {
          ok: true,
          status: 200,
          statusText: 'OK',
          json: async () => ({ co2_volumes: answers[index] }),
        } as unknown as Response
      })
      vi.stubGlobal(
        'fetch',
        createAuthFetch({
          baseFetch: baseFetch as unknown as typeof fetch,
          apiBase: '/api',
          onUnauthorized: vi.fn(),
        })
      )
      return releases
    }

    const figureOf = (wrapper: Awaited<ReturnType<typeof mountSheet>>) =>
      wrapper.find('[data-testid="packaging-co2"] .text-3xl')

    it('does not reopen with the CO2 line still dimmed', async () => {
      const releases = installHeldFetch([2.4, 2.41])
      const wrapper = await mountSheet(held, KEGGED_BATCH)
      await settleCo2()

      // The request the open fired is still out, so the line is dimmed.
      expect(releases).toHaveLength(1)
      expect(figureOf(wrapper).classes()).toContain('opacity-50')

      // Closed before it answers, then opened again on the same batch.
      await wrapper.find('[data-testid="packaging-cancel"]').trigger('click')
      await wrapper.setProps({ open: false })
      await wrapper.setProps({ open: true })

      // Before the reopen asks again, nothing is in flight for this session,
      // so nothing may look pending.
      expect(figureOf(wrapper).classes()).not.toContain('opacity-50')

      // The reopen asks for its own figure (#593).
      await settleCo2()
      expect(releases).toHaveLength(2)

      // The old reply landing afterwards belongs to the closed session: it
      // neither fills the line nor settles the new request's dimming.
      releases[0]()
      await flushPromises()
      expect(figureOf(wrapper).classes()).toContain('opacity-50')
      expect(figureOf(wrapper).text()).not.toContain('2.40')

      releases[1]()
      await flushPromises()
      expect(figureOf(wrapper).classes()).not.toContain('opacity-50')
      expect(figureOf(wrapper).text()).toContain('2.41')
    })

    it('ignores a reply to a request made before the sheet was closed', async () => {
      const releases = installHeldFetch([2.4, 3.84])
      const wrapper = await mountSheet(held, KEGGED_BATCH)
      await settleCo2()
      expect(releases).toHaveLength(1)

      // Closed by the parent rather than by Cancel -- as after a save -- and
      // reopened on a keg at a different pressure, which asks again.
      await wrapper.setProps({ open: false })
      await wrapper.setProps({
        batch: asBatch({ ...KEGGED_BATCH, carb_pressure_psi: 26.1 }),
        open: true,
      })
      await settleCo2()
      expect(releases).toHaveLength(2)

      // The first session's answer arrives first: it is for 10.8 psi, which
      // is no longer on screen, so it must not be shown or settle the line.
      releases[0]()
      await flushPromises()
      expect(figureOf(wrapper).text()).not.toContain('2.40')
      expect(figureOf(wrapper).classes()).toContain('opacity-50')

      releases[1]()
      await flushPromises()
      expect(figureOf(wrapper).text()).toContain('3.84')
      expect(figureOf(wrapper).classes()).not.toContain('opacity-50')
    })
  })

  describe('reopening on the same batch (#593)', () => {
    /** A keg already recorded at 10.8 psi and 4 C: the inputs are complete. */
    const KEGGED_BATCH = {
      id: 12,
      status: 'conditioning',
      package_type: 'keg',
      carbonation_method: 'forced',
      carb_pressure_psi: 10.8,
      carb_temp_c: 4,
    }

    it('asks for the CO2 figure again when reopened with nothing changed', async () => {
      const recorded = installFetch(defaultHandler)
      const wrapper = await mountSheet(held, KEGGED_BATCH)
      await settleCo2()
      expect(co2Calls(recorded)).toHaveLength(1)
      expect(wrapper.find('[data-testid="packaging-co2"]').text()).toContain('2.40')

      await wrapper.find('[data-testid="packaging-cancel"]').trigger('click')
      await wrapper.setProps({ open: false })
      await wrapper.setProps({ open: true })
      await settleCo2()

      // Pre-fill wrote back the same pressure and temperature, so no input
      // "changed" -- the figure must still be asked for, not left blank.
      const calls = co2Calls(recorded)
      expect(calls).toHaveLength(2)
      expect(calls[1].body).toEqual({ psi: 10.8, temp_c: 4 })
      const line = wrapper.find('[data-testid="packaging-co2"]').text()
      expect(line).toContain('2.40')
      expect(line).not.toContain('Fill in the fields above')
    })

    it('asks once, not twice, on a first open', async () => {
      const recorded = installFetch(defaultHandler)
      await mountSheet(held, KEGGED_BATCH)
      await settleCo2()
      await settleCo2()

      expect(co2Calls(recorded)).toHaveLength(1)
    })

    it('asks nothing on reopen while the inputs are incomplete', async () => {
      const recorded = installFetch(defaultHandler)
      const wrapper = await mountSheet(held, BLANK_BATCH)
      await settleCo2()

      await wrapper.setProps({ open: false })
      await wrapper.setProps({ open: true })
      await settleCo2()

      expect(co2Calls(recorded)).toHaveLength(0)
      expect(wrapper.find('[data-testid="packaging-co2"]').exists()).toBe(false)
    })
  })

  it('writes nothing when it is cancelled', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('#pkg-type').setValue('keg')
    await wrapper.find('[data-testid="packaging-cancel"]').trigger('click')
    await flushPromises()

    expect(pkgCalls(recorded)).toHaveLength(0)
    expect(wrapper.emitted('update:open')?.[0]).toEqual([false])
    expect(wrapper.emitted('packaged')).toBeUndefined()
  })
})

describe('BatchPackagingSheet: the suggested keg pressure', () => {
  const held: { current?: VueWrapper } = {}

  beforeEach(() => {
    vi.useFakeTimers()
    specGlobals.clearNuxtState?.()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (path: string) =>
        path.startsWith('/api') ? path.slice(4) : path,
      buildUrl: (path: string) => `/api${path}`,
      checkHealth: vi.fn().mockResolvedValue(true),
      logConfig: vi.fn(),
    }))
  })

  afterEach(() => {
    held.current?.unmount()
    held.current = undefined
    vi.useRealTimers()
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  const withCarbonation = (r: Recorded) =>
    r.url.includes('/calculators/carbonation')
      ? { status: 200, body: { psi: 10.9395, bar: 0.7543 } }
      : defaultHandler(r)

  it('offers the pressure for the target and keg temperature, and Use fills the box', async () => {
    const recorded = installFetch(withCarbonation)
    const wrapper = await mountSheet(held)
    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await wrapper.find('#pkg-target-co2').setValue('2.5')
    await wrapper.find('#pkg-keg-temp').setValue('3')
    await settleCo2()

    const asked = recorded.filter((r) => r.url.includes('/calculators/carbonation'))
    expect(asked.at(-1)?.body).toEqual({ co2_volumes: 2.5, temp_c: 3 })
    const line = wrapper.find('[data-testid="packaging-suggested-pressure"]')
    expect(line.text()).toContain('10.9 psi (0.75 bar)')

    // Offered, not applied: the box is still empty.
    expect((wrapper.find('#pkg-psi').element as HTMLInputElement).value).toBe('')
    await wrapper.find('[data-testid="packaging-use-suggested-pressure"]').trigger('click')
    await flushPromises()
    expect((wrapper.find('#pkg-psi').element as HTMLInputElement).value).toBe('10.94')
    // Now in use: no button to press again.
    expect(wrapper.find('[data-testid="packaging-use-suggested-pressure"]').exists()).toBe(false)
  })

  it('says the temperature in Fahrenheit too, where that is chosen (#460)', async () => {
    installFetch(withCarbonation)
    const wrapper = await mountSheet(held)
    specGlobals.useState('user-preferences', () => ({})).value = { temperatureUnit: 'fahrenheit' }
    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await wrapper.find('#pkg-target-co2').setValue('2.5')
    await wrapper.find('#pkg-keg-temp').setValue('3')
    await settleCo2()
    expect(wrapper.find('[data-testid="packaging-suggested-pressure"]').text()).toContain('at 37.4 °F (3 °C):')
  })

  // ── The same for sugar (#249) ─────────────────────────────────────────────

  /** 20 L at 2.4 volumes, 20 °C: the calculator's own answer. */
  const withPriming = (grams = 117.3) => (r: Recorded) =>
    r.url.includes('/calculators/priming-sugar')
      ? {
          status: 200,
          body: { grams, oz: 4.1, residual_co2_volumes: 0.861, co2_volumes_to_add: 1.539 },
        }
      : defaultHandler(r)
  const sugarBox = (wrapper: VueWrapper) =>
    wrapper.find('#pkg-sugar-g').element as HTMLInputElement
  const suggestedSugar = (wrapper: VueWrapper) =>
    wrapper.find('[data-testid="packaging-suggested-sugar"]')
  const useSugar = (wrapper: VueWrapper) =>
    wrapper.find('[data-testid="packaging-use-suggested-sugar"]')

  it('suggests the sugar, and puts it in the box only when asked', async () => {
    const recorded = installFetch(withPriming())
    const wrapper = await mountSheet(held)
    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    // What it waits for, by name, until it can be worked out.
    expect(suggestedSugar(wrapper).text()).toBe(
      'For a suggestion, fill in: the packaged volume, the target carbonation, the warmest temperature.'
    )
    await wrapper.find('#pkg-volume').setValue('20')
    await wrapper.find('#pkg-target-co2').setValue('2.4')
    expect(suggestedSugar(wrapper).text()).toContain('fill in: the warmest temperature.')
    await wrapper.find('#pkg-priming-temp').setValue('20')
    await wrapper.find('#pkg-sugar-type').setValue('corn')
    await settleCo2()

    const asked = recorded.filter((r) => r.url.includes('/calculators/priming-sugar'))
    expect(asked.at(-1)?.body).toEqual({
      volume_l: 20, carbonation_level: 2.4, temp_c: 20, pressure_psi: 0, sugar_type: 'corn',
    })
    expect(suggestedSugar(wrapper).text()).toContain('Suggested for 2.4 volumes in 20 L that was 20 °C at its warmest: 117 g')
    expect(sugarBox(wrapper).value).toBe('')

    expect(useSugar(wrapper).text()).toBe('Use 117 g')
    await useSugar(wrapper).trigger('click')
    expect(sugarBox(wrapper).value).toBe('117')
    expect(useSugar(wrapper).exists()).toBe(false)
  })

  it('asks for the warmest temperature, as the Tools page does (#263)', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)
    await wrapper.find('[data-testid="packaging-method-priming"]').trigger('click')
    expect(wrapper.find('label[for="pkg-priming-temp"]').text()).toBe(
      'Warmest temperature since fermentation ended (°C)'
    )
    const branch = wrapper.find('[data-testid="packaging-priming-branch"]').text()
    expect(branch).toContain('does not come back when you chill it')
    expect(branch).not.toContain('temperature now')
  })

  it('says that no gravity was recorded, unless the beer is packaged already (#323)', async () => {
    const NONE = 'No gravity is recorded for this batch, so it is not known whether fermentation has finished.'
    installFetch((r) =>
      r.url.includes('/packaging-check')
        ? { status: 200, body: { no_gravity_warning: r.body?.measured_fg ? null : NONE } }
        : defaultHandler(r)
    )
    const wrapper = await mountSheet(held)
    await settleCo2()
    const said = () => wrapper.find('[data-testid="packaging-fermentation-warning"]')
    expect(said().text()).toContain('No gravity is recorded')
    await wrapper.find('#pkg-fg').setValue('1.010')
    await settleCo2()
    expect(said().exists()).toBe(false)
    held.current?.unmount()

    const later = mount(BatchPackagingSheet, mountOptions(BLANK_BATCH, { recordOnly: true }))
    held.current = later
    await settleCo2()
    expect(later.find('[data-testid="packaging-fermentation-warning"]').exists()).toBe(false)
  })

  // ── Fermented under pressure: more CO2 in it, so less sugar ───────────────

  const underPressure = (psi: number | null) => (r: Recorded) =>
    r.url.includes('/packaging-check')
      ? { status: 200, body: { fermentation_pressure_psi: psi } }
      : withPriming()(r)
  const PRIMED = {
    ...BLANK_BATCH, carbonation_method: 'priming', packaged_volume_l: 20,
    target_co2_volumes: 2.4, priming_temp_c: 20,
  }
  const pressureBox = (wrapper: VueWrapper) =>
    wrapper.find('#pkg-priming-pressure').element as HTMLInputElement
  const lastAsked = (recorded: Recorded[], path: string) =>
    recorded.filter((r) => r.url.includes(path)).at(-1)?.body

  it('counts the pressure the readings know, says where it is from, and saves it', async () => {
    const recorded = installFetch(underPressure(14.5))
    const wrapper = await mountSheet(held, PRIMED)
    await settleCo2()
    await settleCo2()
    expect(pressureBox(wrapper).value).toBe('14.5')
    const hint = () => wrapper.find('[data-testid="packaging-priming-pressure-hint"]').text()
    expect(hint()).toContain('From the readings or the fermentation plan')
    expect(lastAsked(recorded, '/calculators/priming-sugar')).toMatchObject({ pressure_psi: 14.5 })

    // Typed over it, or emptied, it is the brewer's and does not come back.
    await wrapper.find('#pkg-priming-pressure').setValue('')
    await settleCo2()
    await settleCo2()
    expect(pressureBox(wrapper).value).toBe('')
    await wrapper.find('#pkg-priming-pressure').setValue('7')
    await wrapper.find('#pkg-sugar-g').setValue('90')
    await settleCo2()
    expect(hint()).not.toContain('From the readings')
    expect(lastAsked(recorded, '/calculators/priming-sugar')).toMatchObject({ pressure_psi: 7 })
    expect(lastAsked(recorded, 'co2-volumes-from-priming')).toMatchObject({ pressure_psi: 7 })
    expect(lastAsked(recorded, '/packaging-check')).toMatchObject({ priming_pressure_psi: 7 })
  })

  it('leaves a pressure that is on the record, and an unknown one empty', async () => {
    installFetch(underPressure(14.5))
    const recordedOne = await mountSheet(held, { ...PRIMED, priming_pressure_psi: 0 })
    await settleCo2()
    expect(pressureBox(recordedOne).value).toBe('0')
    held.current?.unmount()

    installFetch(underPressure(null))
    const unknown = await mountSheet(held, PRIMED)
    await settleCo2()
    expect(pressureBox(unknown).value).toBe('')
  })

  it('leaves the sugar the brewer typed alone', async () => {
    installFetch(withPriming())
    const wrapper = await mountSheet(held, {
      ...BLANK_BATCH, carbonation_method: 'priming', packaged_volume_l: 20,
      target_co2_volumes: 2.4, priming_temp_c: 20, priming_sugar_g: 90,
    })
    await settleCo2()
    expect(suggestedSugar(wrapper).text()).toContain('117 g')
    expect(sugarBox(wrapper).value).toBe('90')
  })

  it('says when no sugar is needed, and suggests none for a target out of range', async () => {
    installFetch(withPriming(0))
    const wrapper = await mountSheet(held, {
      ...BLANK_BATCH, carbonation_method: 'priming', packaged_volume_l: 20,
      target_co2_volumes: 0.8, priming_temp_c: 20,
    })
    await settleCo2()
    expect(suggestedSugar(wrapper).text()).toContain('No sugar needed')
    expect(useSugar(wrapper).exists()).toBe(false)
    await wrapper.find('#pkg-target-co2').setValue('24')
    await settleCo2()
    expect(suggestedSugar(wrapper).exists()).toBe(false)
    expect(wrapper.find('[data-testid="packaging-priming-impossible"]').text()).toBe(
      'Check Target carbonation: only 0.1 to 6 is possible.'
    )
  })

  it('suggests no sugar for a cider whose sugar would do something else', async () => {
    const recorded = installFetch(withPriming())
    const wrapper = await mountSheet(held, {
      ...BLANK_BATCH, carbonation_method: 'priming', packaged_volume_l: 20,
      target_co2_volumes: 2.4, priming_temp_c: 20, beverage_type: 'cider',
      finishing: { priming_warning: 'This cider was stabilised.' },
    })
    await settleCo2()
    expect(suggestedSugar(wrapper).exists()).toBe(false)
    expect(recorded.some((r) => r.url.includes('/calculators/priming-sugar'))).toBe(false)
  })

  it('leaves a pressure the brewer typed alone', async () => {
    installFetch(withCarbonation)
    const wrapper = await mountSheet(held)
    await wrapper.find('[data-testid="packaging-method-forced"]').trigger('click')
    await wrapper.find('#pkg-psi').setValue('12')
    await wrapper.find('#pkg-target-co2').setValue('2.5')
    await wrapper.find('#pkg-keg-temp').setValue('3')
    await settleCo2()

    expect(wrapper.find('[data-testid="packaging-suggested-pressure"]').text()).toContain('10.9 psi')
    expect((wrapper.find('#pkg-psi').element as HTMLInputElement).value).toBe('12')
  })

  it('names the devices the save unassigned', async () => {
    installFetch((r) => {
      if (r.url.includes('/package') && r.method === 'POST') {
        return {
          status: 200,
          body: {
            batch: { id: 11, status: 'packaging' },
            warnings: [] as string[],
            unassigned_devices: ['Hydrometer A', 'Hydrometer B'],
            co2_volumes: null,
            suggested_ready_to_drink_date: null,
          },
        }
      }
      return withCarbonation(r)
    })
    const wrapper = await mountSheet(held)
    const { useToast } = await import('@/composables/useToast')
    const told = vi.spyOn(useToast(), 'info')

    await wrapper.find('#pkg-type').setValue('keg')
    await wrapper.find('[data-testid="packaging-save"]').trigger('click')
    await flushPromises()

    expect(told).toHaveBeenCalledWith(
      'No longer assigned to this batch: Hydrometer A, Hydrometer B.',
      { title: 'Devices unassigned' }
    )
  })

  it('says that saving unassigns the batch\'s hydrometers', async () => {
    installFetch(withCarbonation)
    const wrapper = await mountSheet(held)
    expect(wrapper.find('[data-testid="packaging-devices-note"]').text()).toContain(
      'Hydrometers assigned to this batch'
    )
  })
})
