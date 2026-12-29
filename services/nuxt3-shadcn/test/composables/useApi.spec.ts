import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { ApiError, errorMessageFrom, fetchRefusalText, fieldProblems, saveRefusedAs, useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'
import { specGlobals } from '../utils/specGlobals'

const failing = () =>
  vi.fn().mockResolvedValue({
    ok: false,
    status: 500,
    statusText: 'Server Error',
    json: () => Promise.resolve({ detail: 'boom' }),
  })

describe('useApi mutation error toasts', () => {
  beforeEach(() => {
    useToast().clear()
    // useApi destructures normalizePath from useApiConfig; the global setup
    // mock omits it, so provide a complete one here.
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    }))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    useToast().clear()
  })

  it('emits an error toast when a POST mutation fails', async () => {
    vi.stubGlobal('fetch', failing())
    await useApi().post('/things', { a: 1 })

    const { toasts } = useToast()
    expect(toasts.value).toHaveLength(1)
    expect(toasts.value[0]).toMatchObject({ variant: 'error', message: 'boom' })
  })

  it('emits an error toast when a DELETE mutation fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 404, statusText: 'Not Found' })
    )
    await useApi().delete('/things/1')
    expect(useToast().toasts.value).toHaveLength(1)
    expect(useToast().toasts.value[0].variant).toBe('error')
  })

  it('suppresses the toast when toastOnError is false, but still sets error', async () => {
    vi.stubGlobal('fetch', failing())
    const res = await useApi().post('/things', { a: 1 }, { toastOnError: false })

    expect(useToast().toasts.value).toHaveLength(0)
    expect(res.error.value).toBe('boom')
  })

  it('does not toast on a successful mutation', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ id: 1 }),
      })
    )
    await useApi().post('/things', {})
    expect(useToast().toasts.value).toHaveLength(0)
  })
})

/**
 * What a refused request says to the person who made it.
 *
 * FastAPI uses two shapes for `detail`: a string for a refused request, an
 * array of per-field objects for a refused value. Reading `.detail` for both
 * showed `[object Object]` -- so every validator the backend has, with every
 * sentence it was given to say, came out as nothing at all.
 */
describe('errorMessageFrom', () => {
  it('passes a plain string detail straight through', () => {
    expect(errorMessageFrom({ detail: 'Batch not found' }, 'fallback')).toBe(
      'Batch not found'
    )
  })

  it('reads the message out of a 422 field error, and names the field', () => {
    // The prefix came from review. This test asserted the bare
    // sentence while the sentence was the whole of what was shown; the
    // behaviour it pins has deliberately changed, and the rule it was written
    // for -- the backend's own words reach the brewer instead of
    // `[object Object]` -- is unchanged and still asserted here.
    const body = {
      detail: [
        {
          type: 'value_error',
          loc: ['body', 'brewfather_url'],
          msg:
            'Value error, Only log.brewfather.net is accepted here. Copy the ' +
            "Server Address and Server URL from Brewfather's own settings page.",
        },
      ],
    }
    expect(errorMessageFrom(body, 'fallback')).toBe(
      'Brewfather URL: Only log.brewfather.net is accepted here. Copy the ' +
        "Server Address and Server URL from Brewfather's own settings page."
    )
  })

  it('names the field a refused enum value belongs to', () => {
    // The case the finding was about: the packaging sheet has three closed-set
    // fields, and Pydantic's message says what is wrong without ever saying
    // where.
    const body = {
      detail: [
        {
          loc: ['body', 'package_type'],
          msg: "Input should be 'keg', 'bottles' or 'both'",
        },
      ],
    }
    expect(errorMessageFrom(body, 'fallback')).toBe(
      'Package type: Choose one of these: keg, bottles, both.'
    )
  })

  it('reads a unit suffix back out as a unit', () => {
    // Those columns are named for their units on purpose (design note 3.1),
    // so the error can say "(C)" rather than leaving a stray "c" on the end.
    const body = {
      detail: [
        {
          loc: ['body', 'conditioning_temp_c'],
          msg: 'Input should be a valid number',
        },
      ],
    }
    expect(errorMessageFrom(body, 'fallback')).toBe(
      'Conditioning temp (C): Enter a number.'
    )
    expect(
      errorMessageFrom(
        {
          detail: [
            {
              loc: ['body', 'packaged_volume_l'],
              msg: 'Input should be greater than 0',
            },
          ],
        },
        'fallback'
      )
    ).toBe('Packaged volume (L): Enter a number above 0.')
  })

  it('names a gauge reading\'s unit too, now the box takes psi or bar', () => {
    const body = {
      detail: [{ loc: ['body', 'pressure_bar'], msg: 'Input should be less than or equal to 6' }],
    }
    expect(errorMessageFrom(body, 'fallback')).toBe(
      'Pressure (bar): The largest value here is 6.'
    )
  })

  it('does not say the field name twice', () => {
    // #399's refusal names its own field in a full sentence; prefixing it
    // would read "Status: status cannot be set through...".
    const body = {
      detail: [
        {
          loc: ['body', 'status'],
          msg:
            'Value error, status cannot be set through PUT /batches/{id}. ' +
            'Use PUT /batches/{id}/status, which validates the transition.',
        },
      ],
    }
    expect(errorMessageFrom(body, 'fallback')).toBe(
      'status cannot be set through PUT /batches/{id}. Use ' +
        'PUT /batches/{id}/status, which validates the transition.'
    )
  })

  it('joins several refused fields, each named', () => {
    const body = {
      detail: [
        { loc: ['body', 'name'], msg: 'Value error, name cannot be blank' },
        { loc: ['body', 'device_type'], msg: 'Field required' },
      ],
    }
    expect(errorMessageFrom(body, 'fallback')).toBe(
      'name cannot be blank Device type: This is missing.'
    )
  })

  it('says it in plain words, for a brewer rather than a programmer (#252)', () => {
    const said = (field: string, msg: string) =>
      errorMessageFrom({ detail: [{ loc: ['body', field], msg }] }, 'fallback')
    expect(said('og', 'Input should be greater than or equal to 0.9')).toBe('OG: Write the gravity like 1.050.')
    expect(said('measured_fg', 'Input should be less than or equal to 1.2')).toBe('Measured FG: Write the gravity like 1.050.')
    expect(said('ph', 'Input should be less than or equal to 14')).toBe('pH: The largest value here is 14.')
    expect(said('boil_time', 'Input should be a valid integer, got a number with a fractional part')).toBe('Boil time: Enter a whole number.')
    expect(said('timestamp', 'Input should be a valid datetime or date, input is too short')).toBe('Timestamp: Enter a date.')
    expect(said('notes', 'String should have at most 500 characters')).toBe('Notes: At most 500 characters.')
    expect(said('name', 'cannot be empty. Send a value, or leave the field out to keep the one that is already saved.')).toBe('Name: This is missing.')
    expect(said('amount', 'is too large to store. Send a finite number.')).toBe('Amount: This number is too large.')
  })

  it('gives each field its own complaint, to show beside its box (#252)', () => {
    expect(
      fieldProblems({
        detail: [
          { loc: ['body', 'gravity'], msg: 'Input should be a valid number' },
          { loc: ['body', 'gravity'], msg: 'Input should be greater than 0' },
          { loc: ['body'], msg: 'Value error, give either a keg or bottles' },
        ],
      })
    ).toEqual({ gravity: 'Enter a number.', '': 'give either a keg or bottles' })
    expect(fieldProblems({ detail: 'Batch not found' })).toEqual({})
    expect(fieldProblems(null)).toEqual({})
  })

  it('a refused save says why; without a reason, that only the save failed (#252)', async () => {
    const refused = (body: unknown) =>
      Promise.reject(new ApiError(422, '', body)).catch(saveRefusedAs('Failed to save'))
    await expect(refused({ detail: [{ loc: ['body', 'name'], msg: 'Field required' }] })).rejects.toThrow('Name: This is missing.')
    await expect(refused(null)).rejects.toThrow('Failed to save')
  })

  it('leaves a model-level error to stand on its own', () => {
    // `loc: ["body"]` is a validator on the whole payload: there is no field
    // to send the brewer back to, so inventing one would be worse than silent.
    const body = {
      detail: [{ loc: ['body'], msg: 'Value error, give either a keg or bottles' }],
    }
    expect(errorMessageFrom(body, 'fallback')).toBe(
      'give either a keg or bottles'
    )
  })

  it('says a fault of the server in plain words, not in its own', () => {
    expect(errorMessageFrom({ detail: 'Internal Server Error' }, 'fallback')).toBe('Something went wrong on the server. Try again in a minute.')
    expect(errorMessageFrom({ detail: 'Not authenticated' }, 'fallback')).toBe('You are signed out. Sign in again.')
    // slowapi and a proxy give no sentence at all.
    expect(new ApiError(429, 'Too Many Requests', { error: '300 per 1 minute' }).message).toContain('Wait a minute')
    expect(new ApiError(502, 'Bad Gateway', {}).message).toContain('does not answer right now')
  })

  it('never shows the message $fetch writes for a developer', () => {
    const failed = (more: object) => Object.assign(new Error('[GET] "/api/x": 500 Internal Server Error'), more)
    expect(fetchRefusalText(failed({ status: 500 }), 'fallback')).toBe('Something went wrong on the server. Try again in a minute.')
    expect(fetchRefusalText(failed({ status: 409, data: { detail: 'Used by a batch' } }), 'fallback')).toBe('Used by a batch')
    expect(fetchRefusalText(failed({ cause: new Error("Can't reach HoppyBrew") }), 'fallback')).toBe("Can't reach HoppyBrew")
  })

  it('falls back when there is nothing readable', () => {
    expect(errorMessageFrom({}, 'HTTP 500: Server Error')).toBe(
      'HTTP 500: Server Error'
    )
    expect(errorMessageFrom(null, 'HTTP 500: Server Error')).toBe(
      'HTTP 500: Server Error'
    )
    expect(errorMessageFrom({ detail: [] }, 'HTTP 422')).toBe('HTTP 422')
    expect(errorMessageFrom({ detail: [{ loc: ['body'] }] }, 'HTTP 422')).toBe(
      'HTTP 422'
    )
  })
})
