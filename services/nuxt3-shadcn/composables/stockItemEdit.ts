/**
 * Editing a stock item (#274): the form it starts from, and what another unit
 * does to its amounts. The server converts the history
 * (`stock_ledger_service._change_unit`); the figures here are what the dialog
 * says before that.
 */
import { formatStockQuantity, INVENTORY_UNITS } from '@/composables/inventoryManage'
import type { CreateStockItem, StockItem, UpdateStockItem } from '@/composables/useInventoryLedger'
import { convertUnits } from '@/composables/supplierCost'
import { onlyChanged } from '@/lib/changes'
import { isFilled } from '@/lib/numberBox'
import { tx } from '@/lib/translate'

export interface StockItemForm extends CreateStockItem {
  /** How many of the new unit one of the old is; a number box. */
  unit_factor?: number | string | null
}

export const itemFormFor = (item: StockItem): StockItemForm => ({
  name: item.name,
  category: item.category,
  subcategory: item.subcategory ?? '',
  default_unit: item.default_unit,
  reorder_point: item.reorder_point ?? undefined,
  reorder_quantity: item.reorder_quantity ?? undefined,
  storage_location: item.storage_location ?? '',
  storage_notes: item.storage_notes ?? '',
  notes: item.notes ?? '',
  unit_factor: '',
})

/** The units to choose from, with one the list does not have when it is in use. */
export const unitChoices = (current?: string | null): string[] =>
  current && !INVENTORY_UNITS.includes(current) ? [current, ...INVENTORY_UNITS] : INVENTORY_UNITS

/** Whether anything of the item is in an amount that a new unit has to convert. */
const hasAmounts = (item: StockItem): boolean =>
  !!(item.current_stock || item.last_purchase_date || item.last_usage_date
    || item.reorder_point || item.reorder_quantity)

/** Whether the new unit has no conversion, so the brewer has to say it. */
export const asksForFactor = (item: StockItem, form: StockItemForm): boolean =>
  hasAmounts(item) && convertUnits(1, item.default_unit, form.default_unit) === null

/** One of the old unit in the new one; null while the brewer has not said. */
export function unitSize(item: StockItem, form: StockItemForm): number | null {
  const known = convertUnits(1, item.default_unit, form.default_unit)
  if (known !== null) return known
  const typed = isFilled(form.unit_factor) ? Number(form.unit_factor) : NaN
  return typed > 0 ? typed : null
}

const inNewUnit = (value: number, size: number): number => Number((value * size).toFixed(9))

/** "100 g in stock becomes 100 pcs."; nothing while the unit is the old one. */
export function unitChangeSays(item: StockItem, form: StockItemForm): string | null {
  const size = unitSize(item, form)
  if (form.default_unit === item.default_unit || size === null || !hasAmounts(item)) return null
  const stock = item.current_stock ?? 0
  return tx('{0} in stock becomes {1}. The history and the prices are converted too.', [
    formatStockQuantity(stock, item.default_unit),
    formatStockQuantity(inNewUnit(stock, size), form.default_unit),
  ])
}

/** The reorder numbers in the unit chosen, for the boxes the brewer left alone. */
export function followUnit(item: StockItem, form: StockItemForm, before: number | null): void {
  const size = unitSize(item, form)
  if (size === null) return
  for (const name of ['reorder_point', 'reorder_quantity'] as const) {
    const own = item[name]
    if (own === undefined || own === null) continue
    if (form[name] === inNewUnit(own, before ?? 1)) form[name] = inNewUnit(own, size)
  }
}

const text = (value: unknown): string | null => (isFilled(value) ? String(value).trim() : null)
const number = (value: unknown): number | null => (isFilled(value) ? Number(value) : null)

const fieldsOf = (form: StockItemForm): UpdateStockItem => ({
  name: form.name.trim(),
  category: form.category,
  subcategory: text(form.subcategory),
  default_unit: form.default_unit,
  reorder_point: number(form.reorder_point),
  reorder_quantity: number(form.reorder_quantity),
  storage_location: text(form.storage_location),
  notes: text(form.notes),
})

/**
 * What the Edit dialog sends: what was changed in it. An emptied box is `null`,
 * which empties the field. A reorder number goes with the unit it was typed in;
 * one that only followed another unit is the server's to convert, from what it
 * has by now (#432).
 */
export function itemUpdateFrom(item: StockItem, form: StockItemForm): UpdateStockItem {
  const before = itemFormFor(item)
  followUnit(item, Object.assign(before, { default_unit: form.default_unit, unit_factor: form.unit_factor }), null)
  const body: UpdateStockItem = onlyChanged(
    { ...fieldsOf(before), default_unit: item.default_unit }, fieldsOf(form)
  )
  if ('reorder_point' in body || 'reorder_quantity' in body) body.default_unit = form.default_unit
  if (asksForFactor(item, form)) body.unit_factor = Number(form.unit_factor)
  return body
}
