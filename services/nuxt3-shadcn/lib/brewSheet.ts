/**
 * What stands on the printed brew sheet (#467): every step of the brewing phase
 * in order, with its amounts, temperatures and times. The figures are the brew
 * day page's own, worked out by the same functions; every ingredient of the
 * batch is on it once.
 */
import {
  BREW_DAY_CLEANING_TASKS,
  additionMoment,
  boilLength,
  brewDayBoilAdditions,
  brewDayMashAdditions,
  brewDayWhirlpoolHops,
  isWhirlpoolHop,
  type BoilAddition,
  type BrewDayMiscLine,
  type BrewDayState,
  type BrewDayWorkflowBatch,
  type BrewDayYeastLine,
} from '@/composables/brewDay'
import { mashStepUntimed, toMashChartSteps, type BrewDayMashStep, type LearnedRamps } from '@/composables/brewDayMash'
import type { PitchingRange } from '@/composables/brewDayPitching'
import type { BrewDayWater } from '@/composables/brewDayWater'
import { amountText, weighedText } from '@/lib/amountText'
import { beverageSteps, beverageTypeDefinition, isWortBased } from '@/lib/beverageTypes'
import { dryHopText, isDryHop } from '@/lib/hopTime'
import { batchMustRows, isMustUse, mustAmount } from '@/lib/must'
import { decimalMark } from '@/lib/numbers'
import { tx } from '@/lib/translate'

export interface SheetLine {
  /** When it goes in, or the temperature of the step. */
  when?: string
  name: string
  amount?: string
}
export interface SheetSection {
  title: string
  lines: SheetLine[]
  notes: string[]
}

/** What the page loads beside the batch. */
export interface BrewSheetFacts {
  state: BrewDayState
  mashSteps: BrewDayMashStep[]
  /** Why the mash steps could not be read. */
  mashProblem: string
  mashEndMin: number | null
  learnedRamps: LearnedRamps
  water: BrewDayWater
  pitching: PitchingRange
}
export type BrewSheetBatch = BrewDayWorkflowBatch & { beverage_type?: string | null }

const minutes = (value: number) => tx('{0} min', [decimalMark(Math.round(value * 10) / 10)])
const amountOr = (text: string) => text || tx('no amount')
const litres = (value: number | null) => (value === null ? '—' : `${decimalMark(value)} L`)
const cleaning = (tasks: readonly { label: string }[]): SheetSection => ({
  title: tx('Cleaning'), lines: tasks.map((task) => ({ name: task.label })), notes: [],
})
/** Packs or grams; when the yeast does not say which, the number stands alone (`amountText`). */
const yeastLines = (yeasts: BrewDayYeastLine[]): SheetLine[] =>
  yeasts.map((yeast) => {
    const { amount, amount_is_weight: weighed } = yeast as { amount?: number | null; amount_is_weight?: boolean | null }
    const text = amountText(amount || null, weighed ? 'g' : null)
    return { name: yeast.name ?? '', amount: text && weighed === false ? tx('{0} pkg', [text]) : text }
  })
const miscLine = (misc: BrewDayMiscLine): SheetLine => ({
  when: tx(misc.use || ''), name: misc.name ?? '', amount: amountOr(amountText(misc.amount, misc.unit)),
})

/** The sections that have something in them, in the order they are worked through. */
export function brewSheetSections(batch: BrewSheetBatch, facts: BrewSheetFacts): SheetSection[] {
  const sections = isWortBased(batch.beverage_type) ? wortSections(batch, facts) : mustSections(batch)
  return sections.filter((section) => section.lines.length || section.notes.length)
}

function wortSections(batch: BrewSheetBatch, facts: BrewSheetFacts): SheetSection[] {
  const hops = batch.inventory_hops ?? []
  const miscs = batch.inventory_miscs ?? []
  const fermentables = batch.inventory_fermentables ?? []
  const mash = brewDayMashAdditions(hops, miscs)
  const boil = brewDayBoilAdditions(hops, miscs, fermentables)
  const whirlpool = brewDayWhirlpoolHops(hops)
  const placed = new Set([...mash, ...boil].map((addition) => addition.key))
  const laterHops = hops.filter((hop) => !placed.has(`hop-${hop.id}`) && !isWhirlpoolHop(hop.use))

  return [
    waterAndMalt(facts.water, fermentables.filter((malt) => malt.mashed !== false)),
    mashing(facts, mash),
    boiling(boilLength(batch.recipe?.boil_time), boil),
    {
      title: tx('Whirlpool / hopstand'),
      lines: whirlpool.map(({ name, amount }) => ({ name, amount })),
      notes: whirlpool.length ? [whirlpoolNote(facts.state)] : [],
    },
    chilling(facts.pitching, batch.inventory_yeasts ?? []),
    {
      title: tx('Later'),
      lines: [
        ...laterHops.map((hop) => ({
          when: [tx(hop.use || ''), isDryHop(hop.use) ? dryHopText(hop) : ''].filter(Boolean).join(', '),
          name: hop.name ?? '',
          amount: amountOr(weighedText('hops', hop.amount)),
        })),
        ...miscs.filter((misc) => !placed.has(`misc-${misc.id}`)).map(miscLine),
      ],
      notes: [],
    },
    cleaning(BREW_DAY_CLEANING_TASKS),
  ]
}

function waterAndMalt(water: BrewDayWater, malts: NonNullable<BrewSheetBatch['inventory_fermentables']>): SheetSection {
  const notes: string[] = []
  if (water.sizeMissing) notes.push(tx('This batch has no size, so not all of its water can be worked out.'))
  if (water.mashTunLossL) notes.push(tx('{0} L of it stays behind in the mash tun.', [decimalMark(water.mashTunLossL)]))
  if (water.typedForL) {
    notes.push(tx('You typed the litres for {0} L, and the batch has another size now. Check them in planning.', [decimalMark(water.typedForL)]))
  }
  return {
    title: tx('Water and malt'),
    lines: [
      ...(water.mashWater > 0
        ? [
            { name: tx('Mash water'), amount: litres(water.mashWater) },
            { name: tx('Sparge water'), amount: litres(water.spargeWater) },
          ]
        : [{ name: tx('Water'), amount: litres(water.totalWater) }]),
      ...malts.map((malt) => ({ name: malt.name ?? '', amount: amountOr(weighedText('fermentables', malt.amount)) })),
    ],
    notes,
  }
}

function mashing(facts: BrewSheetFacts, additions: BoilAddition[]): SheetSection {
  const planned = toMashChartSteps(facts.mashSteps, facts.learnedRamps)
  const notes: string[] = []
  if (facts.mashProblem) notes.push(tx('The mash steps could not be read: {0}', [facts.mashProblem]))
  else if (!facts.mashSteps.length) notes.push(tx('No mash profile selected'))
  if (facts.mashEndMin !== null) notes.push(tx('The whole mash takes {0}, with the time to heat up between the steps.', [minutes(facts.mashEndMin)]))
  return {
    title: tx('Mashing'),
    lines: [
      ...additions.map(({ name, amount }) => ({ when: tx('into the mash'), name, amount })),
      ...facts.mashSteps.map((step, i) => {
        const { ramp, temperature } = planned[i]!
        const name = step.name || tx('Step')
        return {
          when: `${decimalMark(temperature)} °C`,
          name: ramp > 0 ? tx('{0} (heat up for {1})', [name, minutes(ramp)]) : name,
          amount: mashStepUntimed(step) ? tx('no time') : Number(step.step_time) ? minutes(Number(step.step_time)) : '',
        }
      }),
    ],
    notes,
  }
}

function boiling(boil: { minutes: number; assumed: boolean }, additions: BoilAddition[]): SheetSection {
  const notes = boil.minutes > 0
    ? [`${tx('Boil length:')} ${minutes(boil.minutes)}`]
    : [tx('This recipe is not boiled: its boil time is 0.')]
  if (boil.assumed) notes.push(tx('The recipe has no boil time, so 60 min is counted.'))
  if (additions.some((addition) => addition.time !== null)) notes.push(tx('Additions — add at the marked time remaining'))
  return {
    title: tx('Boil'),
    lines: additions.map((addition) => ({
      when: addition.time === null ? additionMoment(addition) : minutes(addition.time),
      name: addition.name,
      amount: addition.amount,
    })),
    notes,
  }
}

function whirlpoolNote(state: BrewDayState): string {
  return [
    state.whirlpoolTargetTemp === null ? '' : `${decimalMark(state.whirlpoolTargetTemp)} °C`,
    state.whirlpoolMinutes === null ? '' : minutes(state.whirlpoolMinutes),
  ].filter(Boolean).join(', ')
}

function chilling(pitching: PitchingRange, yeasts: BrewDayYeastLine[]): SheetSection {
  const source = {
    yeast: tx('That is what your yeast works at.'),
    plan: tx('That is where your fermentation plan starts.'),
    general: pitching.kind === 'lager'
      ? tx('That is a general figure for lager yeast: check the packet for yours.')
      : tx('That is a general figure for ale yeast: check the packet for yours.'),
  }[pitching.source]
  return {
    title: tx('Chilling'),
    lines: yeastLines(yeasts),
    notes: [`${tx('Pitch the yeast at {0}–{1} °C.', [decimalMark(pitching.min), decimalMark(pitching.max)])} ${source}`],
  }
}

/** A cider's day: its juice, what treats it, its yeast. */
function mustSections(batch: BrewSheetBatch): SheetSection[] {
  const steps = beverageSteps(batch.beverage_type, 'brewing')
  const label = (key: string) => steps.find((step) => step.key === key)?.label ?? ''
  const wait = steps.find((step) => step.key === 'treat_must')?.waitHours
  const miscs = batch.inventory_miscs ?? []
  const treat = miscs.filter((misc) => isMustUse(misc.use))
  return [
    {
      title: label('prepare_must'),
      lines: batchMustRows(batch).map((row) => ({ name: row.name ?? '', amount: mustAmount(row) })),
      notes: [],
    },
    {
      title: label('treat_must'),
      lines: treat.map((misc) => ({ ...miscLine(misc), when: undefined })),
      notes: treat.length && wait ? [tx('Then wait {0} h before the yeast.', [wait])] : [],
    },
    { title: label('pitch'), lines: yeastLines(batch.inventory_yeasts ?? []), notes: [] },
    { title: tx('Later'), lines: miscs.filter((misc) => !isMustUse(misc.use)).map(miscLine), notes: [] },
    cleaning(beverageTypeDefinition(batch.beverage_type).cleaningTasks),
  ]
}
