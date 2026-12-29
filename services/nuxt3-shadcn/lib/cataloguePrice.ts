/**
 * How the catalogue (#416) writes what a price is for ("per 100 g") and how
 * much is in a pack ("2.5 kg"), from the figures the server gives.
 */
import { shownNumber } from '@/lib/numbers'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

/** How much is in a pack: grams, millilitres or pieces; empty when no shop says. */
export type CataloguePack = Partial<Record<'g' | 'ml' | 'pcs', number>>
/** What a price is compared for: 1000 g, 100 pieces. */
export interface PricePer { amount: number; unit: 'g' | 'ml' | 'pcs' }

/** 1500 g as "1.5 kg", 100 pcs as "100 pieces". */
export function amountText(amount: number, unit: PricePer['unit']): string {
  if (unit === 'pcs') return plural(amount, 'piece')
  const large = amount >= 1000
  return `${shownNumber(large ? amount / 1000 : amount, { atMost: 2 })} ${unit === 'g' ? (large ? 'kg' : 'g') : (large ? 'l' : 'ml')}`
}

/** How much is in the pack, and in what; null when no shop says. */
export function packSize(pack: CataloguePack | null | undefined): PricePer | null {
  const [unit, amount] = Object.entries(pack ?? {})[0] ?? []
  return unit && amount ? { amount, unit: unit as PricePer['unit'] } : null
}

export function packText(pack: CataloguePack | null | undefined): string {
  const size = packSize(pack)
  return size ? amountText(size.amount, size.unit) : ''
}

/** "per kg", "per 100 g", "each"; empty for a price that is for the pack. */
export function perText(per: PricePer | null | undefined): string {
  if (!per) return ''
  if (per.amount === 1 && per.unit === 'pcs') return tx('each')
  if (per.amount === 1000 && per.unit === 'g') return tx('per kg')
  if (per.amount === 1000 && per.unit === 'ml') return tx('per litre')
  return tx('per {0}', [amountText(per.amount, per.unit)])
}
