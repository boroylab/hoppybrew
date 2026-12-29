/**
 * The inventory ledger's request helper: JSON in and out, and a refusal
 * thrown as an `Error` with the server's sentence and the status.
 *
 * Internal to `composables/useInventoryLedger`, which is the public face of
 * these modules and re-exports what callers use. This folder is not
 * auto-imported by Nuxt (only the top level of `composables/` is).
 */

import { errorMessageFrom, refusalWords } from '@/composables/useApi'

/** `apiFetch(endpoint, options)`: `endpoint` is the path after `/api`. */
export type LedgerFetch = <T>(endpoint: string, options?: RequestInit) => Promise<T>

export function ledgerFetch(buildUrl: (path: string) => string): LedgerFetch {
  // Helper for API calls
  const apiFetch = async <T>(endpoint: string, options?: RequestInit): Promise<T> => {
    const url = buildUrl(`/api${endpoint}`)
    const response = await fetch(url, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...options?.headers,
      },
    })
    if (!response.ok) {
      const errorBody = (await response.json().catch(() => ({}))) as { message?: unknown } | null
      // The message as before, with the status alongside it: the shopping
      // list's bulk order tells a 409 (already moved on) from a failure (#581).
      const otherwise =
        (typeof errorBody?.message === 'string' && errorBody.message) || refusalWords(response.status)
      throw Object.assign(new Error(errorMessageFrom(errorBody, otherwise)), { status: response.status })
    }
    if (response.status === 204) return undefined as T
    return response.json()
  }

  return apiFetch
}
