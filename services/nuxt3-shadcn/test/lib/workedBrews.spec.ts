/**
 * Worked brews, the pages' side: `services/backend/tests/fixtures/worked_brews.json`
 * holds about twenty brews with every figure worked out on paper, the working and
 * the source of each formula. The backend's `test_worked_brews.py` holds the server
 * to them. Most figures a page shows are the server's; this holds what the
 * pages work out themselves to the same paper:
 *
 * | figure                          | shown on                    | works it out              |
 * | ------------------------------- | --------------------------- | ------------------------- |
 * | mash, sparge and total water    | Water card, brew day        | `useBatchWaterVolumes`    |
 * | OG at the pot's own efficiency  | planning                    | `useBatchEquipmentSelection` |
 * | brewing salts                   | Tools, Water Adjust         | `waterSalts`              |
 * | attenuation                     | recipe page, notes          | `NotesBlock.vue`          |
 * | bar beside psi                  | wherever a pressure is      | `lib/pressure`            |
 * | EBC of a colour kept in SRM     | wherever a colour is        | `lib/colour`              |
 * | gravity of a juice in Brix      | recipe editor               | `lib/must`                |
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import NotesBlock from '@/components/recipe/NotesBlock.vue'
import { brewDayWater } from '@/composables/brewDayWater'
import { measuredOgHint, type PlanningLossProfile } from '@/composables/useBatchEquipmentSelection'
import { fermenterVolumeFromWater, plannedLosses, plannedWater } from '@/composables/useBatchWaterVolumes'
import { computeWaterAdjustments, waterMisses, type WaterIonProfile } from '@/composables/waterSalts'
import { storedColourToEbc } from '@/lib/colour'
import { brixToSg } from '@/lib/must'
import { formatPressure } from '@/lib/pressure'

interface Figure { is: number; within: number; how?: string }
interface Water {
  batch_size_l: number
  mashed_kg: number
  boil_minutes: number
  mash_thickness_l_per_kg?: number
  pot: PlanningLossProfile | null
  mash_l: Figure
  sparge_l: Figure
  total_l: Figure
}
interface Brew {
  name: string
  recipe?: Record<string, unknown> & { og?: number; fg?: number }
  figures?: Record<string, Figure>
  water?: Water
  salts?: { volume_l: number; source: WaterIonProfile; target: WaterIonProfile; grams: Record<string, Figure> }
  pressure?: { psi: Figure; bar: Figure }[]
  at_efficiency?: { measured_pct: number; sugar_share: Figure; og: Figure }
  juice_brix?: { brix: number; gravity: Figure }
}

const { brews } = JSON.parse(
  readFileSync(resolve(__dirname, '../../../backend/tests/fixtures/worked_brews.json'), 'utf-8')
) as { brews: Brew[] }

/** The brews that have this part, each with its name for the test's title. */
const having = <Part extends keyof Brew>(part: Part) =>
  brews.filter((brew) => brew[part]).map((brew) => [brew.name, brew] as [string, Brew & Required<Pick<Brew, Part>>])

const close = (actual: number | null | undefined, figure: Figure, what: string) => {
  expect(actual, `${what}: ${figure.how ?? ''}`).toBeTypeOf('number')
  expect(Math.abs(actual! - figure.is), `${what} is ${actual}, not ${figure.is}: ${figure.how ?? ''}`).toBeLessThanOrEqual(figure.within)
}

describe('worked brews, what the pages work out', () => {
  it.each(having('water'))('%s: the water, the same in planning and on brew day', (_name, { water }) => {
    const typed = water.mash_thickness_l_per_kg ? { mash_thickness_l_per_kg: water.mash_thickness_l_per_kg } : {}
    const inputs = {
      batchSizeL: water.batch_size_l,
      grainKg: water.mashed_kg,
      boilMinutes: water.boil_minutes,
      ...plannedLosses(water.pot, typed),
    }
    const planned = plannedWater(inputs, typed)
    close(planned.mashWater, water.mash_l, 'mash')
    close(planned.spargeWater, water.sparge_l, 'sparge')
    close(planned.totalWater, water.total_l, 'total')
    // The same water forwards fills the fermenter as asked.
    expect(fermenterVolumeFromWater(planned.totalWater!, inputs)).toBeCloseTo(water.batch_size_l, 0)

    const brewDay = brewDayWater(
      {
        batch_size: water.batch_size_l,
        water_plan: typed,
        recipe: { boil_time: water.boil_minutes },
        inventory_fermentables: [{ amount: water.mashed_kg, mashed: true }, { amount: 3, mashed: false }],
      } as never,
      water.pot
    )
    expect(brewDay).toMatchObject(planned)
  })

  it.each(having('salts'))('%s: the salts for a water worked out from them', (_name, { salts }) => {
    const answer = computeWaterAdjustments(salts.source, salts.target, salts.volume_l)
    for (const [salt, grams] of Object.entries(answer.salts)) {
      close(grams, salts.grams[salt] ?? { is: 0, within: 0.03 }, salt)
    }
    expect(waterMisses(salts.source, salts.target, answer.finalWater).filter((miss) => !miss.close)).toEqual([])
  })

  it.each(having('pressure'))('%s: a pressure in both units', (_name, { pressure }) => {
    for (const { psi, bar } of pressure) {
      const [, shownPsi, shownBar] = /^([\d.]+) psi \(([\d.]+) bar\)$/.exec(formatPressure(psi.is)!)!
      close(Number(shownPsi), psi, 'psi')
      close(Number(shownBar), bar, 'bar')
    }
  })

  it.each(having('at_efficiency'))('%s: the OG at the efficiency the pot measured', (_name, brew) => {
    const { measured_pct, sugar_share, og } = brew.at_efficiency
    const hint = measuredOgHint(
      { og: brew.figures!.og!.is, efficiency_pct: Number(brew.recipe!.efficiency), kettle_sugar_share: sugar_share.is },
      { measured_from_brews: { brewhouse_efficiency_pct: { mean: measured_pct, brews: 2 } } } as never
    )
    close(hint?.og, og, 'OG')
  })

  it.each(having('figures'))('%s: the attenuation on the recipe page', (_name, { recipe, figures }) => {
    const og = recipe!.og ?? figures!.og!.is
    const fg = recipe!.fg ?? figures!.fg!.is
    const notes = mount(NotesBlock, { props: { recipe: { ...recipe, est_og: figures!.og!.is, est_fg: figures!.fg!.is } as never } })
    expect(notes.text()).toContain(`Attenuation:${((100 * (og - fg)) / (og - 1)).toFixed(1)}%`)
    expect(notes.text()).toContain(og.toFixed(3))
    expect(notes.text()).toContain(fg.toFixed(3))
  })

  it.each(having('juice_brix'))('%s: a juice given in Brix', (_name, { juice_brix }) => {
    close(brixToSg(juice_brix.brix), juice_brix.gravity, 'gravity')
  })

  it('shows a colour kept in SRM as 1.97 times as much EBC', () => {
    expect(storedColourToEbc(10)).toBeCloseTo(19.7)
  })
})
