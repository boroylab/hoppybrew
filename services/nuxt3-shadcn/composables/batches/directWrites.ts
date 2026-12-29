/**
 * The batch writes that bypass `useApi` and the shared batch cache: the
 * new-batch form and what is entered during a brew day.
 *
 * Internal to `composables/useBatches`, which is the public face of these
 * modules and re-exports what callers use. This folder is not auto-imported
 * by Nuxt (only the top level of `composables/` is).
 */

import { requestApiJson } from '@/composables/useApi'
import type { Batch, BatchIngredientKind, IngredientAmountBase } from './types'

export function batchDirectWrites(buildUrl: (path: string) => string) {
  /**
   * Create a batch from the new-batch form. Resolves the new batch.
   *
   * Plain `fetch` with only a Content-Type, as `pages/batches/newBatch.vue`
   * sent it (#5): no toast and no shared-cache update, unlike `create`, and
   * not `$fetch`. Rejects with an `ApiError` on a non-2xx
   * answer and with fetch's own error when there is no answer.
   */
  const createBatchFromForm = (batch: Record<string, unknown>) =>
    requestApiJson<{ id: string | number }>(buildUrl('/batches'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(batch),
    })

  /**
   * Save what was changed on a batch, with `base`: the same fields as they were
   * before (`lib/changes.ts`). The server merges it, `brew_day_state` key by
   * key, and answers the batch as it is now: a field with another value than
   * was sent was changed elsewhere too, and is not overwritten.
   *
   * For `useBatchOutbox`, so no toast and no shared-cache update: the brew day
   * saves on every change. Rejects with an `ApiError` (see `useApi.ts`) on a
   * non-2xx answer and with fetch's own error when there is no answer.
   */
  const saveBatchChanges = (
    batchId: number | string,
    changes: Record<string, unknown> & { base: Record<string, unknown> },
    signal?: AbortSignal
  ) =>
    requestApiJson<Batch>(buildUrl(`/batches/${batchId}`), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(changes),
      signal,
    })

  /**
   * One amount of the plan, with what the page showed when it was typed, as
   * `saveIngredientAmount` sends it. Rejects like the two above, and for the
   * same caller: `useBatchOutbox`, and the planning card before it has to.
   */
  const sendIngredientAmount = (
    batchId: number | string,
    kind: BatchIngredientKind,
    ingredientId: number,
    amount: number,
    base?: IngredientAmountBase,
    signal?: AbortSignal
  ) =>
    requestApiJson<Batch>(buildUrl(`/batches/${batchId}/ingredients/${kind}/${ingredientId}`), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ amount, base }),
      signal,
    })

  return { createBatchFromForm, saveBatchChanges, sendIngredientAmount }
}
