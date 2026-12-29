/**
 * The words the server names a product with: what it is ("Keg disconnect"),
 * its properties ("Beer side") and our categories (modules/product_words.py
 * and modules/product_taxonomy.py). test/build/productWords.spec.ts keeps the
 * list the same as theirs.
 *
 * In a catalogue they are "Beer side##product": "Glass" is a material here and
 * "Wheat" a malt, and either may be another word elsewhere.
 */
import { currentLanguage, tx } from '@/lib/translate'

export const PRODUCT_WORDS: readonly string[] = [
  'Keg disconnect', 'Keg coupler (A, S, M, D)', 'Keg', 'Mini keg', 'Beer tap', 'Tap tower', 'Beer cooler / kegerator',
  'Drip tray', 'Tap handle', 'CO2 regulator', 'Gas bottle / cartridge', 'Carbonation stone', 'Pressure relief valve',
  'Spunding valve', 'Hose', 'Push-in fitting', 'Threaded fitting', 'Tri-clamp part', 'Camlock', 'Insulation',
  'Hose clip', 'Seal / gasket', 'Gas splitter', 'Check valve', 'Ball valve', 'Fermenter', 'Airlock', 'Stopper / bung',
  'Temperature controller', 'Glycol chiller', 'Aeration stone', 'Heating belt / pad', 'Hydrometer', 'Refractometer',
  'Thermometer', 'Pressure gauge', 'pH meter / strips', 'Scale', 'Measuring glass', 'Brush', 'Washer / cleaning kit',
  'Cleaner / sanitiser', 'Bottle / can', 'Crown cap', 'Cork', 'Bottle capper', 'Bottle filler', 'Filter',
  'Siphon / racking', 'Pump', 'Wort chiller', 'Fruit press / crusher', 'Grain mill', 'Brewing system', 'Kettle / pot',
  'False bottom / sieve', 'Hop filter / bag', 'Mash paddle / spoon', 'Magnetic stirrer', 'Milling service',
  'Spare part / accessory', 'Book', 'Gift voucher', 'Beer glass', 'Starter kit', 'Beer enhancer', 'Carbonation drops',
  'Beer kit', 'Salts & acids', 'Enzyme', 'Oak', 'Spice / flavouring', 'Yeast nutrient', 'Finings', 'Sugar',
  'Malt extract', 'Hops', 'Malt / grain', 'Yeast', 'Side', 'Keg system', 'Connection', 'Material', 'Flow control',
  'Form', 'Type', 'Kind of malt', 'Variety', 'Strain', 'Size', 'Volume', 'Thread', 'Beer side', 'Gas side',
  'Ball lock', 'Pin lock', 'A, flat', 'S, bayonet', 'M, combi', 'D, Sankey', 'Push-in', 'Hose barb',
  'Stainless steel', 'Plastic', 'Brass', 'Silicone', 'With flow control', 'Pellets', 'Whole cones', 'Cryo',
  'Gypsum', 'Calcium chloride', 'Magnesium sulphate', 'Baking soda', 'Chalk', 'Lactic acid', 'Phosphoric acid',
  'Citric acid', 'Tartaric acid', 'Malic acid', 'Ascorbic acid', 'Acid', 'Coriander', 'Cinnamon', 'Orange peel',
  'Lemon peel', 'Vanilla', 'Star anise', 'Cardamom',
  'Dextrose', 'Lactose', 'Candi sugar', 'Maltodextrin', 'Irish moss', 'Gelatine', 'Star San', 'PBW', 'Oxygen cleaner',
  'Peracetic acid', 'Electronic, floating', 'Alcohol meter', 'Glass', 'Meter', 'Strips', 'Test liquid', 'CO2',
  'Nitrogen', 'Pilsner', 'Pale ale', 'Lager', 'Munich', 'Vienna', 'Wheat', 'Rye', 'Oat', 'Caramel', 'Chocolate',
  'Roasted', 'Smoked', 'Acidulated', 'Melanoidin', 'Biscuit', 'Rice', 'Maize', 'Flaked', 'Unmalted', 'Malts & grains',
  'Yeast & bacteria', 'Sugars & extracts', 'Additives & finings', 'Water treatment', 'Beer kits & recipes',
  'Kettles & brewing systems', 'Brewing system parts & accessories', 'Milling', 'Mashing & lautering',
  'Wort chilling', 'Pumps', 'Starter kits', 'Fermenters', 'Fermenter accessories', 'Pressure fermentation & spunding',
  'Temperature control', 'Hydrometers, refractometers & sensors', 'Thermometers', 'pH & acidity', 'Pressure gauges',
  'Scales', 'Measuring cups & lab glass', 'Cleaners & sanitisers', 'Brushes, washers & cleaning kits',
  'Bottle & can fillers', 'Cappers & corkers', 'Caps, corks & closures', 'Bottles, cans & growlers',
  'Siphons & racking', 'Filtering', 'Kegs & mini kegs', 'Keg lids, posts & parts', 'Couplers & disconnects',
  'CO2, gas & regulators', 'Gas & beer lines', 'Keg filling & carbonating', 'Taps, shanks & tap parts',
  'Kegerators, coolers & party taps', 'Drip trays', 'Glasses & jugs', 'Tri-clamp', 'Push-in & quick connectors',
  'Threaded fittings & adapters', 'Ball valves & check valves', 'Hoses & tubing', 'Hose clamps, insulation & tools',
  'O-rings & gaskets', 'Spare parts', 'Gift vouchers & gifts', 'Books & courses', 'Soda & cold brew',
  'Wine, cider & other crafts', 'Everything else', 'Ingredients', 'Brewing', 'Fermentation', 'Measuring',
  'Cleaning & sanitising', 'Bottling', 'Kegging', 'Dispensing', 'Fittings & hoses', 'Seals & spare parts', 'Other',
]

const known = new Set(PRODUCT_WORDS)

/** One of the server's words in the chosen language; a size ("9.5 mm") as a figure. */
export const productWord = (word: string): string =>
  known.has(word)
    ? tx(`${word}##product`)
    : currentLanguage() === 'en' ? word : word.replace(/(\d)\.(?=\d)/g, '$1,')
