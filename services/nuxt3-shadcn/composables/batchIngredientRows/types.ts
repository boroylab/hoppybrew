/**
 * The planning card's ingredient rows: their shapes, the amount a box shows
 * and the small helpers every part of `useBatchIngredientRows` shares.
 * Moved out of `useBatchIngredientRows.ts` (#66), which still exports every
 * name it did.
 */
import type { Ref } from 'vue'
import type { useInventoryLedger } from '@/composables/useInventoryLedger'
import type { IngredientAmountBase } from '@/composables/batches/types'
import { shownAmount } from '@/lib/amountText'
import { numberOf } from '@/lib/numberBox'

/** The two lists whose amounts are edited on the planning card. */
export type EditableIngredientKind = 'fermentables' | 'hops'

/** How an amount typed on the planning card is saved (#604). */
export interface IngredientAmountSaves {
  /**
   * Save `amount` on the batch's own row. Resolves the sentence to show when
   * it was not saved, '' when the brewer has been told already, or null when
   * it was. `base` is what the page showed when the typing began (#307); a
   * save brings it up to date.
   */
  save: (
    kind: EditableIngredientKind,
    ingredientId: number,
    amount: number,
    base: IngredientAmountBase
  ) => Promise<string | null>
  /** False for a viewer: the API refuses a viewer's write. */
  canEdit: () => boolean
  toast: { error: (message: string) => unknown }
}

export { shownAmount }

/** What a box holds as an amount, or null when it is not one. */
export function typedAmount(kind: EditableIngredientKind, text: unknown): number | null {
  const amount = numberOf(String(text ?? ''))
  if (amount === null || amount < 0) return null
  return kind === 'hops' ? shownAmount('hops', amount) : amount
}

/** What the server says of a row's stock beside the amount (#250). */
export interface StockHints {
  /** Stock that may be the ingredient under another name; not counted. */
  suggestions?: { id: number; name: string; unit: string; on_hand: number }[]
  /** The stock item the brewer said it is. */
  chosenStock?: string
  /** "5 of 10 kg taken": this batch took another amount than the row asks for (#379). */
  takenNote?: string
  /** What is on hand when it cannot be counted in the row's unit: "1,400 ml" of a malt. */
  stockNote?: string
  /** Other batches after the same stock, while it is not enough for all: "Alfa (#7)" and "100 g" (#381). */
  neededBy?: { name: string; amount: string }[]
}

/** The open shopping-list rows of one ingredient, as one order (sharedOrders.ts). */
export interface IncomingOrder {
  /** The newest shopping-list row: a new amount goes on it. */
  id: number
  productId?: number
  /** What that row is written in. */
  unit?: string
  /** In the unit of the planning row, like `others`. */
  total: number
  /** The part of `total` on the older rows. */
  others: number
  /** What could not be counted in that unit: "1 pkg" of a size nobody knows. */
  note?: string
}

/** What a row says of the shopping list beside `onOrder` and the amount. */
export interface OrderShare {
  incoming?: IncomingOrder
  /** What the list holds of it for other batches; not counted for this one (#381). */
  forOthers?: { name: string; amount: string }[]
  orderNote?: string
  /** What the shopping list holds, as last read or saved: the box's undo. */
  savedOrderAmount?: number
  /** The part of `orderAmount` on rows other than `wantedItemId` (#628). */
  orderOtherAmount?: number
}

export type FermentablePlanningRow = StockHints & OrderShare & {
  batch_item_id?: number
  name: string
  amount: number
  originalAmount: number
  savedAmount: number
  percentage: number
  /** False for what the mash does not see: sugar, extract, additions after the boil. */
  mashed?: false
  add_after_boil?: true
  type?: string
  color?: number
  stockAmount: number
  stockUnit: 'kg'
  /** This batch took it from stock already. */
  taken?: boolean
  onOrder: boolean
  orderAmount: number
  wantedItemId?: number
  supplierProductId?: number
}

export type HopPlanningRow = StockHints & OrderShare & {
  batch_item_id?: number
  name: string
  amount: number
  originalAmount: number
  savedAmount: number
  alpha?: number
  use: string
  time?: number
  stockAmount: number
  stockUnit: 'g'
  /** This batch took it from stock already. */
  taken?: boolean
  onOrder: boolean
  orderAmount: number
  wantedItemId?: number
  supplierProductId?: number
}

export type MiscPlanningRow = StockHints & OrderShare & {
  batch_item_id?: number
  name: string
  amount: number
  originalAmount: number
  /** Empty when the batch's row does not say what the amount is in. */
  unit: string
  type?: string
  use?: string
  time?: number
  stockAmount: number
  stockUnit: string
  /** This batch took it from stock already. */
  taken?: boolean
  onOrder: boolean
  orderAmount: number
  wantedItemId?: number
  supplierProductId?: number
}

export type PlanningRow = FermentablePlanningRow | HopPlanningRow | MiscPlanningRow

export type BoilScheduleItem = {
  kind: 'hop' | 'misc' | 'fermentable'
  tooltip: string
  /** Minutes of boil left; null for what is not on the timeline. */
  time: number | null
  firstWort?: true
  sugar?: true
  afterBoil?: true
}

export type BoilScheduleGroup = {
  time: number
  items: BoilScheduleItem[]
}

/** What a malt, hop and misc row share about the shopping list. */
export type OrderableRow = Pick<
  MiscPlanningRow,
  'batch_item_id' | 'name' | 'onOrder' | 'orderAmount' | 'wantedItemId' | 'supplierProductId'
> & OrderShare

/** The reason a request failed, for a toast: the server's sentence when there is one. */
export const failureReason = (error: unknown) => {
  const reason = (error as { message?: string } | null)?.message
  return reason ? `: ${reason}` : '.'
}

/**
 * A planning row as it is once a request answers: the same row, or the one
 * that replaced it if the list was read from the batch again meanwhile.
 */
export function currentRow<Row extends { batch_item_id?: number }>(
  list: Row[],
  row: Row
): Row | undefined {
  return (
    list.find((r) => r === row) ??
    (row.batch_item_id == null
      ? undefined
      : list.find((r) => r.batch_item_id === row.batch_item_id))
  )
}

/** The saved product links, by kind and ingredient name. */
export type IngredientSourcing = Partial<Record<'fermentable' | 'hop' | 'misc', Record<string, number>>>

/** The fields of the batch the parts below read. */
export interface IngredientRowsBatch {
  id?: number | string | null
  batch_name?: string | null
  batch_number?: string | number | null
  ingredient_sourcing?: IngredientSourcing | null
  status?: string | null
  batch_size?: number | null
}

/**
 * What the rows are read from: the batch's name (for the shopping list), its
 * own ingredient lists and its saved product links. A `Batch` fits, and so
 * does a plain record (the specs mount it with one). The lists are read field
 * by field, so they stay `unknown` here (#239).
 */
export interface BatchIngredientSource extends IngredientRowsBatch {
  inventory_fermentables?: unknown
  inventory_hops?: unknown
  inventory_miscs?: unknown
}

/** What the parts of `useBatchIngredientRows` share (#66). */
export interface IngredientRowsContext {
  batch: Ref<IngredientRowsBatch | null | undefined>
  inventoryLedger: ReturnType<typeof useInventoryLedger>
  amounts: IngredientAmountSaves
  fermentablesData: Ref<FermentablePlanningRow[]>
  hopsData: Ref<HopPlanningRow[]>
  miscsData: Ref<MiscPlanningRow[]>
}
