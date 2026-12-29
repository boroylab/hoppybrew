/**
 * What is chosen while a batch is planned and kept on this device until the
 * server has it (#352), as what is entered on the brew day is.
 *
 * `useBatchOutbox` keeps and sends it; the batch page shows the batch with it
 * (`withPlanned`), so planning and brew day use the same figures meanwhile.
 */
import type { Batch } from '@/composables/useBatches'
import { tx } from '@/lib/translate'
import type { UnsavedChanges } from '@/lib/unsavedChanges'

/** Each column with its name on the page. */
export const PLANNED_CHOICES: Record<string, string> = {
  batch_name: tx('Batch Name'),
  batch_number: tx('Batch Number'),
  brewer: tx('Brewer'),
  equipment_id: tx('Equipment Profile'),
  water_plan: tx('Water'),
  source_water_profile_id: tx('Source Water'),
  target_water_profile_id: tx('Target Brewing Profile'),
  water_profile_id: tx('Target Brewing Profile'),
  mash_profile_id: tx('Mash Profile'),
  yeast_calc_settings: tx('Yeast Calculator'),
  fermentation_profile_id: tx('Fermentation Profile'),
  style_id: tx('Style'),
}

/** An amount of the plan, by its row: `inventory_hops/41`. */
const AMOUNT = /^inventory_(fermentables|hops)\/(\d+)$/
export const amountPath = (kind: 'fermentables' | 'hops', id: number) => `inventory_${kind}/${id}`
export function plannedAmount(path: string) {
  const [, kind, id] = AMOUNT.exec(path) ?? []
  return kind ? { kind: kind as 'fermentables' | 'hops', id: Number(id) } : null
}

/** The amounts that wait, as one text to watch. */
export const waitingAmounts = (unsaved: UnsavedChanges): string =>
  Object.entries(unsaved).filter(([path]) => plannedAmount(path)).map(([path, { to }]) => `${path}=${to}`).join()

/** What it is called on the page; undefined for what is not of the plan. */
export const plannedName = (path: string): string | undefined =>
  Object.hasOwn(PLANNED_CHOICES, path) ? PLANNED_CHOICES[path]
    : plannedAmount(path) ? tx('Ingredient amounts') : undefined

export const isPlannedChoice = (path: string): boolean => plannedName(path) !== undefined

/** The choices as a batch from the server has them. The style is its recipe's. */
export const plannedIn = (batch: Batch, path: string): unknown =>
  path === 'style_id' ? batch.recipe?.style_id : (batch as unknown as Record<string, unknown>)[path]

/**
 * What a choice was before, to tell when another device changed it too, and the
 * phase it was made in: what the brew day works with does not go into one that
 * has started since (#427).
 */
export const plannedBefore = (batch: Batch, path: string): { from: unknown; phase: string } => ({
  from: plannedIn(batch, path) ?? null,
  phase: batch.status,
})

/** The batch as it is planned here: with the choices still waiting for the server. */
export function withPlanned(batch: Batch, unsaved: UnsavedChanges): Batch {
  const waiting = Object.entries(unsaved).filter(([path]) => isPlannedChoice(path))
  if (!waiting.length) return batch
  const { style_id, ...columns } = Object.fromEntries(
    waiting.filter(([path]) => !plannedAmount(path)).map(([path, { to }]) => [path, to])
  )
  for (const kind of ['fermentables', 'hops'] as const) {
    const amounts = new Map(waiting.flatMap(([path, { to }]) => (plannedAmount(path)?.kind === kind ? [[path, to]] : [])))
    if (!amounts.size) continue
    columns[`inventory_${kind}`] = batch[`inventory_${kind}`]?.map((row) => {
      const path = amountPath(kind, Number(row.id))
      return amounts.has(path) ? { ...row, amount: amounts.get(path), display_amount: null } : row
    })
  }
  const recipe = style_id === undefined || !batch.recipe ? batch.recipe : { ...batch.recipe, style_id }
  return { ...batch, ...columns, recipe } as Batch
}
