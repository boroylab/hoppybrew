/**
 * Why a product is suggested under "Goes with it", as the server writes it
 * (modules/product_goes_with.py): a reason of its own, what the two have in
 * common, and whether they were bought together. test/lib/goesWith.spec.ts
 * keeps the list the same as the server's.
 */
import { productWord } from '@/lib/productWords'
import { tx } from '@/lib/translate'

export const GOES_WITH_REASONS: readonly string[] = [
  'Sanitise it before use', 'Yeast for the brew', 'Hops for the brew', 'Crush the malt', 'Adjust the mash water',
  'Malt for the brew', 'Hop spider or bag for the boil', 'Yeast nutrient and finings',
  'Airlock and bung for the fermenter', 'Check the mash pH', 'Fresh yeast for the kit', 'A fermenter for the kit',
  'Brewing sugar or extract', 'Caps for bottling', 'Parts and accessories for it', 'Chill the wort',
  'Clean it after the brew day', 'Check the mash temperature', 'The system it fits', 'Malt to crush',
  'Water hose for the chiller', 'Hose clamps', 'Check the wort temperature', 'Pump the wort through',
  'Hose for the pump', 'Quick camlock connections', 'Tri-clamp connections', 'A first beer kit', 'Read the gravity',
  'Watch the fermentation temperature', 'Keep the temperature steady', 'Ferment under pressure',
  'The fermenter it fits', 'Read the pressure', 'Gas and beer line', 'Line connectors',
  'A fermenter that takes pressure', 'Check the temperature', 'A fermenter to keep cool or warm',
  'Test jar or cylinder', 'Correct the reading for temperature', 'Salts and acids to adjust it', 'Set the pressure',
  'Spunding valve', 'Measuring cups and cylinders', 'Brushes and washers', 'Cleaner and sanitiser',
  'Caps for the bottles', 'Cap the bottles', 'Bottles to fill', 'Caps that fit it', 'Bottles to cap',
  'A capper for these caps', 'Fill the bottles', 'Bottle washer and brushes', 'Tubing for the siphon',
  'Tubing for the filter', 'Taps the keg', 'Sets the CO2 pressure', 'Spare keg seals', 'Lids, posts and parts',
  'Sanitise the keg before filling', 'The keg it fits', 'A tap to pour from', 'A keg it taps', 'Spare seals',
  'Gas line', 'Gas-side coupler or disconnect', 'Spare gauge', 'Connectors for this line', 'Coupler or disconnect',
  'Hose clamps and a cutter', 'A keg to fill', 'Coupler for the keg', 'Beer line to the tap',
  'Drip tray under the tap', 'Spare tap seals', 'A keg to pour from', 'Clamp or ferrule of the same size',
  'Gasket of the same size', 'Valve of the same size', 'The other half, same size', 'Hose for it',
  'Spare camlock seals', 'Line that fits', 'Other connectors for the same line', 'Seals and gaskets',
  'Fittings with the same thread', 'Clamps and ferrules', 'Hose barbs and fittings', 'Hose to clamp',
  'Clamp of the same size', 'Keep seals clean and lubricated', 'CO2 for the bubbles', 'Bought together before',
]

const known = new Set(GOES_WITH_REASONS)

/** "Taps the keg · fits Ball lock", in the chosen language. */
export const goesWithReason = (said: string): string =>
  said.split(' · ').map((part) => {
    if (part === 'bought together before') return tx('bought together before')
    if (part.startsWith('fits ')) return tx('fits {0}', [part.slice(5).split(', ').map(productWord).join(', ')])
    return known.has(part) ? tx(part) : part
  }).join(' · ')
