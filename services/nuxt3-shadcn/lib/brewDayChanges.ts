/**
 * What a change of the brew day or the plan is called and how its value reads, for the
 * lines about what is not saved yet (`BrewDayUnsaved.vue`).
 */
import { BREW_DAY_FIELDS, formatClock, formatGravity, formatLitres } from '@/composables/brewVolumes'
import { SPARGE_HEAT_OFF } from '@/composables/brewDay'
import { BREW_DAY_PATH } from '@/composables/useBatchOutbox'
import { decimalMark } from '@/lib/numbers'
import { plannedName } from '@/lib/plannedChoices'
import { tx } from '@/lib/translate'

type Kind = 'clock' | 'number' | 'celsius' | 'minutes' | 'litres' | 'gravity'

const VALUE: Record<Kind, (value: number) => string | null> = {
  clock: (value) => formatClock(String(value)),
  number: (value) => decimalMark(value),
  celsius: (value) => `${decimalMark(value)} °C`,
  minutes: (value) => `${decimalMark(value)} min`,
  litres: formatLitres,
  gravity: formatGravity,
}

const FIELDS: Record<string, [string, Kind]> = {
  brewStartedAt: [tx('Brew timer'), 'clock'],
  mashStartedAt: [tx('Mash timer'), 'clock'],
  boilStartedAt: [tx('Boil timer'), 'clock'],
  whirlpoolStartedAt: [tx('Whirlpool timer'), 'clock'],
  mashPh: [tx('Measured mash pH'), 'number'],
  mashCorrections: [tx('Corrective measures'), 'number'],
  spargeHeatMinutes: [tx('Sparge water heat-up minutes'), 'minutes'],
  whirlpoolTargetTemp: [tx('Whirlpool target'), 'celsius'],
  whirlpoolActualTemp: [tx('Whirlpool temperature'), 'celsius'],
  whirlpoolMinutes: [tx('Whirlpool minutes'), 'minutes'],
  chillTemp: [tx('Current wort temp (°C)'), 'celsius'],
}

/** Ticks and lists, by the part of the page they are on. */
const PARTS: Record<string, string> = {
  init: tx('Initialization'),
  boilAdditionsDone: tx('Boil'),
  whirlpoolHopsDone: tx('Whirlpool'),
  mashActuals: tx('Mash steps'),
  chillTransferred: tx('Chilling'),
  chillPitched: tx('Chilling'),
  cleaning: tx('Cleaning'),
}

export interface BrewDayChangeText {
  label: string
  say: (value: unknown) => string
}

/** `null` for what the app notes by itself: nothing a brewer entered. */
export function brewDayChangeText(path: string): BrewDayChangeText | null {
  // Goes back by itself when it cannot be saved, so its value is never asked about.
  const planned = plannedName(path)
  if (planned) return { label: planned, say: String }
  const [name, , last] = path.replace(BREW_DAY_PATH, '').split('/')
  const column = BREW_DAY_FIELDS.find((field) => field.key === path)
  const [label, kind] = column
    ? [column.label, column.unit === 'SG' ? ('gravity' as const) : ('litres' as const)]
    : (FIELDS[name] ?? [PARTS[name], last === 'ramp' ? 'minutes' : last === 'temp' ? 'celsius' : 'number'])
  if (!label) return null
  return {
    label,
    say: (value) =>
      value === null || value === undefined || value === '' || value === SPARGE_HEAT_OFF
        ? tx('empty')
        : (VALUE[kind as Kind](value as number) ?? String(value)),
  }
}
