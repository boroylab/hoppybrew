/**
 * Base API composable for HoppyBrew backend communication
 * Provides consistent error handling, loading states, and request management
 */

import { fromServer } from '@/lib/translateServer'
import { ref, shallowRef } from 'vue'
import type { Ref } from 'vue'
import { useToast } from '@/composables/useToast'
import { tx } from '@/lib/translate'

interface ApiResponse<T> {
  data: Ref<T | null>
  loading: Ref<boolean>
  error: Ref<string | null>
}

/**
 * The unit suffixes the schema's column names carry, and how to print them.
 *
 * Deliberate, not incidental: every numeric column added for the finishing
 * phases is named for its unit (`_c`, `_l`, `_g`, `_psi`) precisely because a
 * bare number whose unit lives nowhere is unreadable -- design note 3.1, where
 * `brewfather_data.carbonation.force` took a reverse-engineered calculation to
 * establish as psi. Reading the suffix back out puts the unit in the error
 * message too, and lands on the same wording as the form labels
 * ("Packaged volume (L)", "Priming sugar (g)").
 */
const FIELD_UNITS: Record<string, string> = {
  c: 'C',
  l: 'L',
  g: 'g',
  psi: 'psi',
  // A gauge reading (`pressure_bar`): the box takes psi or bar, so a refusal
  // says which unit its number is in.
  bar: 'bar',
}

/** Words of a field's name that a brewer writes his own way. */
const SHORT_NAMES: Record<string, string> = {
  og: 'OG', fg: 'FG', sg: 'SG', abv: 'ABV', ibu: 'IBU', ph: 'pH', co2: 'CO2', url: 'URL',
}

/**
 * Which field a 422 entry is about, as a sentence can say it.
 *
 * FastAPI's `loc` is a path: `["body", "package_type"]` for a declared field,
 * `["body", 0, "name"]` inside a list, `["body"]` for a model-level validator.
 * The last string in it is the field, and the wrappers carry nothing a brewer
 * can use. Underscores become spaces and the first letter is capitalised, so
 * `package_type` reads "Package type" rather than being left as a Python
 * identifier, and a unit suffix becomes a unit.
 *
 * Returns `''` when there is no field to name -- a model-level error, or a
 * `loc` of nothing but wrappers -- and the message then stands on its own.
 */
const fieldFromLoc = (loc: unknown): string => {
  const field = fieldKey(loc)
  if (!field) return ''

  const segments = field.split('_')
  // Only when there is something left in front of it: a field called exactly
  // `g` is a field name, not a unit with no subject.
  const unit =
    segments.length > 1 ? FIELD_UNITS[segments[segments.length - 1]] : undefined
  if (unit) segments.pop()

  const words = segments.map((word) => SHORT_NAMES[word] ?? word).join(' ')
  const label = tx(words.startsWith('pH') ? words : words.charAt(0).toUpperCase() + words.slice(1))
  return unit ? `${label} (${unit})` : label
}

/** The last name in a 422 entry's path: the field, or '' for the whole form. */
const fieldKey = (loc: unknown): string => {
  if (!Array.isArray(loc)) return ''
  const named = loc.filter(
    (part): part is string => typeof part === 'string' && !['body', 'query', 'path'].includes(part)
  )
  return named[named.length - 1] ?? ''
}

/** What one 422 entry says is wrong, in a brewer's words. */
const problemOf = (entry: { msg?: unknown; loc?: unknown }): string => {
  if (typeof entry.msg !== 'string') return ''
  // Out of the range of a gravity: say how one is written.
  if (/(gravity|_og|_fg|_sg|^og|^fg|potential)$/.test(fieldKey(entry.loc)) && / equal to (0\.9|1\.2)$/.test(entry.msg)) {
    return tx('Write the gravity like 1.050.')
  }
  // Pydantic prefixes a value error with "Value error, "; that is for a
  // developer reading a stack trace, not for someone filling in a form.
  return fromServer(entry.msg.replace(/^Value error,\s*/, ''))
}

/**
 * What is wrong with each field of a refused form (422), by the field's name,
 * to show beside its box (#252). What is about the form as a whole is under ''.
 */
export const fieldProblems = (body: unknown): Record<string, string> => {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (!Array.isArray(detail)) return {}
  const problems: Record<string, string> = {}
  for (const entry of detail as { msg?: unknown; loc?: unknown }[]) {
    const problem = problemOf(entry)
    if (problem) problems[fieldKey(entry.loc)] ??= problem
  }
  return problems
}

/**
 * What a refused request means, where the server gives no sentence of its own:
 * the number of the status alone tells a brewer nothing.
 */
export const refusalWords = (status: number): string => {
  if (status === 401) return tx('You are signed out. Sign in again.')
  if (status === 403) return tx('Your account is not allowed to do this.')
  if (status === 404) return tx('It is not there any more. It may have been deleted.')
  if (status === 429) return tx('Too many requests at once. Wait a minute and try again.')
  // A proxy in front of HoppyBrew answers these while it starts or updates.
  if (status >= 502 && status <= 504) return tx('HoppyBrew does not answer right now. Try again in a minute.')
  if (status >= 500) return tx('Something went wrong on the server. Try again in a minute.')
  return tx('The server refused it (HTTP {0}).', [status])
}

/** What the server's framework writes by itself, which is no sentence for a brewer. */
const STOCK_WORDS: Record<string, number> = {
  'Internal Server Error': 500,
  'Not Found': 404,
  'Could not validate credentials': 401,
  'Not authenticated': 401,
}

/**
 * The message out of a FastAPI error body.
 *
 * FastAPI answers a refused *value* (422) with `detail` as an **array** of
 * per-field objects, and a refused *request* (400/404/409) with `detail` as a
 * string. Reading `.detail` for both put `[object Object]` in front of the
 * brewer every time a validator spoke -- found at 390x844 on the preview while
 * entering a Brewfather URL with the wrong host, where the backend
 * had a sentence ready about what to paste and the UI threw it away.
 *
 * Each 422 entry is prefixed with the field it is about (a review point).
 * Pydantic's own message says what is wrong and never says *where*: a
 * packaging sheet with three closed-set fields refused "Input should be 'keg',
 * 'bottles' or 'both'" with nothing to say which box to go back to, and two
 * refused fields at once read as one run-on sentence. The field name is only
 * dropped for a message that already carries it -- a hand-written validator
 * that names its own field would otherwise say it twice.
 *
 * Several fields are joined, because a form can refuse more than one at once.
 */
export const errorMessageFrom = (
  body: unknown,
  fallback: string
): string => {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string' && detail) {
    return Object.hasOwn(STOCK_WORDS, detail) ? refusalWords(STOCK_WORDS[detail]) : fromServer(detail)
  }
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item === 'string') return item
        const entry = item as { msg?: unknown; loc?: unknown }
        const text = problemOf(entry)
        if (!text) return ''
        const field = fieldFromLoc(entry.loc)
        if (!field) return text
        // A validator that already names its field -- #399's `status cannot be
        // set through PUT /batches/{id}` is one -- does not need it twice.
        if (text.toLowerCase().includes(field.toLowerCase())) return text
        return `${field}: ${text}`
      })
      .filter(Boolean)
    if (parts.length) return parts.join(' ')
  }
  return fallback
}

/**
 * What a refused upload says when the 413 carries no sentence of its own.
 *
 * The backend's 413 names the limit ("File too large. The maximum size is
 * 5 MB."), but a reverse proxy in front of it answers 413 with an HTML page,
 * and that would otherwise fall back to a generic "import failed".
 */
export const TOO_LARGE_MESSAGE =
  tx('The file is too large for the server to accept. Try a smaller file.')

/**
 * The message for a refused file upload: the server's own sentence where
 * there is one (`errorMessageFrom`), else for a 413 that the file is too
 * large, else `fallback`.
 */
export const uploadRefusalMessage = (
  status: number,
  body: unknown,
  fallback: string
): string => errorMessageFrom(body, status === 413 ? TOO_LARGE_MESSAGE : fallback)

/**
 * The JSON body of a failed response, or `{}` when there is not one.
 *
 * Both failure modes are the same to the caller: a response with no body at
 * all rejects, and a mock or a non-JSON error page makes `json()` throw
 * outright. Either way there is nothing to read and the fallback sentence
 * stands.
 */
export const readErrorBody = async (response: Response): Promise<unknown> => {
  try {
    return await response.json()
  } catch {
    return {}
  }
}

/**
 * A request the API answered with a non-2xx status (#5).
 *
 * Carries everything a caller used to read off the `Response` itself -- the
 * status, and the error body as `readErrorBody` returns it -- so moving a call
 * out of a component into a composable does not take away what the component
 * words its message from. `message` is the server's own sentence where there
 * is one (`errorMessageFrom`), else what the status means (`refusalWords`).
 *
 * A request that never got an answer (offline, an expired Cloudflare Access
 * session) is *not* an `ApiError`: it stays the `TypeError` `fetch` throws, with
 * the message the auth plugin gave it (#433). Callers tell the two apart with
 * `instanceof ApiError`, or with `onRefused` / `refusedAs` below.
 */
export class ApiError extends Error {
  readonly status: number
  readonly statusText: string
  readonly body: unknown

  constructor(status: number, statusText: string, body: unknown) {
    super(errorMessageFrom(body, refusalWords(status)))
    this.name = 'ApiError'
    this.status = status
    this.statusText = statusText
    this.body = body
  }
}

/** How long a save waits for an answer before it is kept for later. */
export const GIVE_UP_MS = 15_000

/** Refusals that pass by themselves, or with signing in again. */
const TRY_AGAIN = [401, 408, 425, 429]

/**
 * HoppyBrew itself read the request and says no: it always says why. A proxy
 * answers 404 or 403 too while the app behind it restarts, with a page of its
 * own, and that is about no batch (#424). Its 413 does count: what is too
 * large for it now is too large later.
 */
const saidByServer = ({ status, body }: ApiError): boolean => {
  const detail = (body as { detail?: unknown } | null)?.detail
  return status === 413 || (typeof detail === 'string' && detail !== '') || Array.isArray(detail)
}

/** Nobody said no: no answer, or trouble that passes. The same request can be sent again. */
export const maySendAgain = (error: unknown): boolean =>
  !(error instanceof ApiError) || error.status >= 500 || TRY_AGAIN.includes(error.status) || !saidByServer(error)

/** The `ApiError` for a failed response, with its body read. */
export const apiErrorFrom = async (response: Response): Promise<ApiError> =>
  new ApiError(
    response.status,
    response.statusText,
    await readErrorBody(response)
  )

/**
 * One request to the API, for the domain composables (#5).
 *
 * `url` is already built (`buildUrl('/x')` at the call site, so the literal
 * stays where the backend's route-contract test can read it), and `init` is
 * passed to `fetch` untouched: method, headers and body are exactly what the
 * caller wrote. Goes through the global `fetch`, so the auth plugin's wrapper
 * adds the bearer token as it does for every other call.
 *
 * Resolves the `Response` on 2xx without reading it; rejects with an
 * `ApiError` otherwise.
 */
export const sendApiRequest = async (
  url: string,
  init?: RequestInit
): Promise<Response> => {
  const response = init === undefined ? await fetch(url) : await fetch(url, init)
  if (!response.ok) throw await apiErrorFrom(response)
  return response
}

/** `sendApiRequest`, then the JSON body of the 2xx answer. */
export const requestApiJson = async <T = unknown>(
  url: string,
  init?: RequestInit
): Promise<T> => {
  const response = await sendApiRequest(url, init)
  return (await response.json()) as T
}

/**
 * A `.catch` handler that deals with a refused request (`ApiError`) and lets
 * anything else -- a network failure, a bug -- carry on as it was.
 *
 *   const rows = await listThings().catch(onRefused(() => []))
 */
export const onRefused =
  <T>(handle: (error: ApiError) => T) =>
  (error: unknown): T => {
    if (error instanceof ApiError) return handle(error)
    throw error
  }

/**
 * A refused request as the settings cards word it: the server's own sentence,
 * else what the status means.
 */
export const refusalText = (error: ApiError): string =>
  errorMessageFrom(error.body, refusalWords(error.status))

/**
 * The same from what `$fetch` throws, which keeps the body in `data`. Its own
 * message is for a developer (`[GET] "/api/…": 500 …`): with no body it says
 * what the status means, and with no answer what became of the request.
 */
export const fetchRefusalText = (error: unknown, message: string): string => {
  const refused = error as { data?: unknown; status?: number; cause?: unknown; message?: string } | null | undefined
  if (refused?.data) return errorMessageFrom(refused.data, message)
  if (refused?.status) return refusalWords(refused.status)
  return (refused?.cause as Error | undefined)?.message || refused?.message || message
}

/**
 * A `.catch` handler that turns a refused request into the caller's own
 * sentence, for screens that show a fixed message rather than the server's.
 *
 *   profile.value = await getProfile(id).catch(refusedAs('Failed to load'))
 */
export const refusedAs = (message: string) =>
  onRefused<never>(() => {
    throw new Error(message)
  })

/**
 * The same for a save: why it was refused where the server says so, else
 * `message`. A brewer can do something about "Name: This is missing." and
 * nothing about "Failed to save" (#252).
 */
export const saveRefusedAs = (message: string) =>
  onRefused<never>((error) => {
    throw new Error(errorMessageFrom(error.body, message))
  })

interface MutationOptions {
  /**
   * Surface a user-facing error toast automatically when the request fails.
   * On by default so failed writes never look like success; pass `false` when
   * the caller renders the error inline itself (avoids a double message).
   */
  toastOnError?: boolean
  /** The failure itself, where its message is not enough: was it refused, or not answered? */
  onError?: (error: unknown) => void
}

export const useApi = () => {
  const { apiBaseUrl, normalizePath } = useApiConfig()
  const toast = useToast()
  const API_BASE_URL = apiBaseUrl
  // Build request URL, tolerating endpoints that already include a /api prefix
  // (avoids /api/api/... under the same-origin base).
  const url = (endpoint: string) => `${API_BASE_URL}${normalizePath(endpoint)}`

  /**
   * Generic GET request
   */
  async function get<T>(endpoint: string): Promise<ApiResponse<T>> {
    const data = shallowRef<T | null>(null)
    const loading = ref(true)
    const error = ref<string | null>(null)

    try {
      const response = await fetch(url(endpoint), {
        method: 'GET',
        headers: {
          Accept: 'application/json',
        },
      })

      if (!response.ok) {
        throw await apiErrorFrom(response)
      }

      data.value = await response.json()
    } catch (e) {
      error.value = e instanceof Error ? e.message : tx('Unknown error occurred')
      console.error(`API GET ${endpoint} failed:`, e)
    } finally {
      loading.value = false
    }

    return { data, loading, error }
  }

  /**
   * Generic POST request
   */
  async function post<T, D = unknown>(
    endpoint: string,
    body: D,
    options: MutationOptions = {}
  ): Promise<ApiResponse<T>> {
    const data = shallowRef<T | null>(null)
    const loading = ref(true)
    const error = ref<string | null>(null)

    try {
      const response = await fetch(url(endpoint), {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(body),
      })

      if (!response.ok) {
        throw await apiErrorFrom(response)
      }

      // 204 is a success without a body: reading one would report a failure.
      data.value = response.status === 204 ? null : await response.json()
    } catch (e) {
      const message = e instanceof Error ? e.message : tx('Unknown error occurred')
      error.value = message
      console.error(`API POST ${endpoint} failed:`, e)
      if (options.toastOnError !== false) toast.error(message)
    } finally {
      loading.value = false
    }

    return { data, loading, error }
  }

  /**
   * Generic PUT request
   */
  async function put<T, D = unknown>(
    endpoint: string,
    body: D,
    options: MutationOptions = {}
  ): Promise<ApiResponse<T>> {
    const data = shallowRef<T | null>(null)
    const loading = ref(true)
    const error = ref<string | null>(null)

    try {
      const response = await fetch(url(endpoint), {
        method: 'PUT',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(body),
      })

      if (!response.ok) {
        throw await apiErrorFrom(response)
      }

      // 204 is a success without a body: reading one would report a failure.
      data.value = response.status === 204 ? null : await response.json()
    } catch (e) {
      const message = e instanceof Error ? e.message : tx('Unknown error occurred')
      error.value = message
      console.error(`API PUT ${endpoint} failed:`, e)
      options.onError?.(e)
      if (options.toastOnError !== false) toast.error(message)
    } finally {
      loading.value = false
    }

    return { data, loading, error }
  }

  /**
   * Generic PATCH request (partial update)
   */
  async function patch<T, D = unknown>(
    endpoint: string,
    body: D,
    options: MutationOptions = {}
  ): Promise<ApiResponse<T>> {
    const data = shallowRef<T | null>(null)
    const loading = ref(true)
    const error = ref<string | null>(null)

    try {
      const response = await fetch(url(endpoint), {
        method: 'PATCH',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(body),
      })

      if (!response.ok) {
        throw await apiErrorFrom(response)
      }

      // 204 is a success without a body: reading one would report a failure.
      data.value = response.status === 204 ? null : await response.json()
    } catch (e) {
      const message = e instanceof Error ? e.message : tx('Unknown error occurred')
      error.value = message
      console.error(`API PATCH ${endpoint} failed:`, e)
      if (options.toastOnError !== false) toast.error(message)
    } finally {
      loading.value = false
    }

    return { data, loading, error }
  }

  /**
   * Generic DELETE request
   */
  async function del<T>(
    endpoint: string,
    options: MutationOptions = {}
  ): Promise<ApiResponse<T>> {
    const data = shallowRef<T | null>(null)
    const loading = ref(true)
    const error = ref<string | null>(null)

    try {
      const response = await fetch(url(endpoint), {
        method: 'DELETE',
        headers: {
          Accept: 'application/json',
        },
      })

      if (!response.ok) {
        // Read the body, like the other mutations do (#436). A refused
        // delete is the one case where the server has something to say that
        // the status code cannot: `DELETE /users/{id}` answers 409 with the
        // reason -- the last administrator, or the account you are signed in
        // with -- and the status alone told the admin none of it.
        throw await apiErrorFrom(response)
      }

      // DELETE may return 204 No Content or a response body
      if (response.status !== 204) {
        data.value = await response.json()
      }
    } catch (e) {
      const message = e instanceof Error ? e.message : tx('Unknown error occurred')
      error.value = message
      console.error(`API DELETE ${endpoint} failed:`, e)
      if (options.toastOnError !== false) toast.error(message)
    } finally {
      loading.value = false
    }

    return { data, loading, error }
  }

  return {
    get,
    post,
    put,
    patch,
    delete: del,
  }
}
