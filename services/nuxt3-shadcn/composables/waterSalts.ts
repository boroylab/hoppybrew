/**
 * The salt bookkeeping behind the Water Adjust tab on the Tools page.
 *
 * This is the one piece of maths that stays in the browser (#428): it has no
 * backend counterpart. Extracted from pages/tools.vue (#66), so it can be
 * tested on its own.
 */

import { tx } from '@/lib/translate'

/** The six ions the tab asks for, in ppm. */
export interface WaterIonProfile {
  calcium: number
  magnesium: number
  sodium: number
  chloride: number
  sulfate: number
  bicarbonate: number
}

/** The ions in the order the boxes appear, with the name the brewer reads. */
export const ION_LABELS = {
  calcium: tx('Calcium'),
  magnesium: tx('Magnesium'),
  sodium: tx('Sodium'),
  chloride: tx('Chloride'),
  sulfate: tx('Sulfate'),
  bicarbonate: tx('Bicarbonate'),
} as const

// What 1 g of each salt gives in 1 litre, in mg (so ppm), and its molecular
// weight. The figure is the share of the ion in the salt x 1000, not a percentage:
// that asked for ten times too much salt (#221).
export const BREWING_SALTS = {
  gypsum: {
    name: tx('Gypsum (CaSO4·2H2O)'),
    calcium: 233,
    sulfate: 558,
    mw: 172.2,
  },
  calcium_chloride: {
    name: tx('Calcium Chloride dihydrate (CaCl2·2H2O)'),
    calcium: 273,
    chloride: 482,
    mw: 147,
  },
  epsom: {
    name: tx('Epsom Salt (MgSO4·7H2O)'),
    magnesium: 99,
    sulfate: 390,
    mw: 246.5,
  },
  table_salt: {
    name: tx('Table Salt (NaCl)'),
    sodium: 393,
    chloride: 607,
    mw: 58.4,
  },
  baking_soda: {
    name: tx('Baking Soda (NaHCO3)'),
    sodium: 274,
    bicarbonate: 726,
    mw: 84,
  },
  chalk: { name: tx('Chalk (CaCO3)'), calcium: 400, bicarbonate: 0, mw: 100 },
}

export type BrewingSalts = typeof BREWING_SALTS

export interface WaterAdjustmentResult {
  /** Grams of each salt for the whole volume. */
  salts: { [key: string]: number }
  /** The water after those additions, in ppm. */
  finalWater: WaterIonProfile
}

/**
 * Salt additions that take `source` towards `target` in `volume` litres, and
 * the water they leave.
 */
export function computeWaterAdjustments(
  source: WaterIonProfile,
  target: WaterIonProfile,
  volume: number
): WaterAdjustmentResult {
  const salts = BREWING_SALTS
  const adjustments: { [key: string]: number } = {}
  const results = { ...source }

  // Calculate differences needed
  const deltaCa = target.calcium - source.calcium
  const deltaMg = target.magnesium - source.magnesium
  const deltaNa = target.sodium - source.sodium
  const deltaHCO3 = target.bicarbonate - source.bicarbonate

  // Initialize salt additions
  adjustments.gypsum = 0
  adjustments.calcium_chloride = 0
  adjustments.epsom = 0
  adjustments.table_salt = 0
  adjustments.baking_soda = 0

  // Magnesium adjustment
  if (deltaMg > 0) {
    adjustments.epsom = (deltaMg / salts.epsom.magnesium) * volume
    results.magnesium += deltaMg
    results.sulfate += (deltaMg / salts.epsom.magnesium) * salts.epsom.sulfate
  }

  // Sodium adjustment
  if (deltaNa > 0) {
    if (deltaHCO3 > 0) {
      // Prefer baking soda if bicarbonate is also needed
      const sodaNeeded = Math.min(
        deltaNa / salts.baking_soda.sodium,
        deltaHCO3 / salts.baking_soda.bicarbonate
      )
      adjustments.baking_soda = sodaNeeded * volume
      results.sodium += sodaNeeded * salts.baking_soda.sodium
      results.bicarbonate += sodaNeeded * salts.baking_soda.bicarbonate

      // Remaining sodium with table salt
      const remainingNa = target.sodium - results.sodium
      if (remainingNa > 0) {
        adjustments.table_salt = (remainingNa / salts.table_salt.sodium) * volume
        results.sodium += remainingNa
        results.chloride +=
          (remainingNa / salts.table_salt.sodium) * salts.table_salt.chloride
      }
    } else {
      adjustments.table_salt = (deltaNa / salts.table_salt.sodium) * volume
      results.sodium += deltaNa
      results.chloride +=
        (deltaNa / salts.table_salt.sodium) * salts.table_salt.chloride
    }
  }

  // Calcium last, with gypsum before calcium chloride: what the Epsom salt has
  // brought of the sulfate and the table salt of the chloride is not added again (#340).
  const deltaSO4 = target.sulfate - results.sulfate
  const deltaCl = target.chloride - results.chloride
  if (deltaCa > 0 && deltaSO4 > 0) {
    const gypsumNeeded = Math.min(
      deltaCa / salts.gypsum.calcium,
      deltaSO4 / salts.gypsum.sulfate
    )
    adjustments.gypsum = gypsumNeeded * volume
    results.calcium += gypsumNeeded * salts.gypsum.calcium
    results.sulfate += gypsumNeeded * salts.gypsum.sulfate
  }

  // Remaining calcium needs
  const remainingCa = target.calcium - results.calcium
  if (remainingCa > 0 && deltaCl > 0) {
    const cacl2Needed = Math.min(
      remainingCa / salts.calcium_chloride.calcium,
      deltaCl / salts.calcium_chloride.chloride
    )
    adjustments.calcium_chloride = cacl2Needed * volume
    results.calcium += cacl2Needed * salts.calcium_chloride.calcium
    results.chloride += cacl2Needed * salts.calcium_chloride.chloride
  }

  return {
    salts: adjustments,
    finalWater: results,
  }
}

/** A figure of the final water that is not what was asked for. */
export interface WaterMiss {
  ion: keyof WaterIonProfile
  /** As shown: whole ppm. */
  reached: number
  target: number
  /** Within 10 % or 5 ppm: the water report and the scale are no better than that. */
  close: boolean
  /** What the brewer can do about it. */
  help: string
}

/** How to get closer to a target that the salts pass, or stop short of. */
function missHelp(ion: keyof WaterIonProfile, source: WaterIonProfile, target: WaterIonProfile, over: boolean): string {
  if (over) {
    if (source[ion] > target[ion]) {
      return ion === 'bicarbonate'
        ? tx('Your water has more to begin with, and salts only add. Use an acid, dilute it with distilled or reverse osmosis water, or accept it.')
        : tx('Your water has more to begin with, and salts only add. Dilute it with distilled or reverse osmosis water, or accept it.')
    }
    // Only these two come along with a salt that is there for something else.
    return ion === 'sulfate'
      ? tx('It comes with the Epsom salt. Ask for less magnesium, or accept it.')
      : tx('It comes with the table salt. Ask for less sodium, or accept it.')
  }
  switch (ion) {
    case 'bicarbonate':
      return tx('More baking soda would bring more sodium than you ask for. Ask for more sodium, or accept it.')
    case 'calcium':
      return tx('More gypsum or calcium chloride would bring more sulfate or chloride than you ask for. Ask for more of one of them, or accept it.')
    case 'sulfate':
      return tx('More gypsum would bring more calcium than you ask for, and more Epsom salt more magnesium. Ask for more of one of them, or accept it.')
    default:
      return tx('More calcium chloride would bring more calcium than you ask for, and more table salt more sodium. Ask for more of one of them, or accept it.')
  }
}

/** Every figure that, as it is shown, is not its target (#264). */
export function waterMisses(source: WaterIonProfile, target: WaterIonProfile, final: WaterIonProfile): WaterMiss[] {
  return (Object.keys(ION_LABELS) as (keyof WaterIonProfile)[]).flatMap((ion) => {
    const reached = Math.round(final[ion])
    const wanted = Math.round(target[ion])
    if (reached === wanted) return []
    const close = Math.abs(reached - wanted) <= Math.max(5, wanted / 10)
    return [{ ion, reached, target: wanted, close, help: missHelp(ion, source, target, reached > wanted) }]
  })
}
