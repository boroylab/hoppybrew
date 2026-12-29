/** Texts that said something else in Slovak and Czech than in English, or nothing at all. */
import { afterEach, describe, expect, it, vi } from 'vitest'
import czech from '@/public/locales/cs.json'
import slovak from '@/public/locales/sk.json'
import { formatViews } from '@/composables/videoText'
import { amountText, savedAmountText } from '@/lib/amountText'
import { keptFigures } from '@/lib/plannedFigures'
import { setLanguage, tx } from '@/lib/translate'

const LANGUAGES = { sk: slovak, cs: czech }
afterEach(() => setLanguage('en'))

describe.each(['sk', 'cs'] as const)('in %s', (code) => {
  const start = () => setLanguage(code, LANGUAGES[code])

  it('says that a cider was not treated, not that it could not be saved (#451)', () => {
    start()
    for (const text of ['The cider was not stabilised.', 'The cider was not back-sweetened.', 'The must was not treated.']) {
      expect(tx(text)).not.toBe(text)
      expect(tx(text)).not.toMatch(/uloži/)
    }
  })

  it('writes the figures of one sentence alike (#457)', () => {
    start()
    const said = keptFigures({
      beverage_type: 'beer',
      planned_figures: { og: 1.056, fg: 1.012, abv: 5.8, worked_out: { og: 1.049, fg: 1.01, abv: 5.1 } },
    })
    expect(said).toContain('OG 1,056, FG 1,012, ABV 5,8%')
    expect(said).not.toMatch(/\d\.\d/)
  })

  it('has its own word for packs and pieces, but saves the English one (#457)', () => {
    start()
    expect([amountText(1.5, 'pkg'), amountText(3, 'pcs')]).toEqual(['1,5 bal.', '3 ks'])
    expect(savedAmountText(1.5, 'pkg')).toBe('1.5 pkg')
  })

  it('joins two missing volumes with its own word (#457)', async () => {
    // The names of the volumes are looked up once, when the module is read.
    vi.resetModules()
    ;(await import('@/lib/translate')).setLanguage(code, LANGUAGES[code])
    const { whereItWentRows } = await import('@/composables/brewVolumes')
    const rows = whereItWentRows({
      where_it_went: {
        status: 'recorded', start: { volume: 'water_in_volume_l', litres: 30 }, end: { volume: 'packaged_volume_l', litres: 18 },
        rows: [{ key: 'all', label: 'Together', steps: [], status: 'recorded', litres: 12, pct: 40, merged_over: ['pre_boil_volume_l', 'post_boil_volume_l'], gain_l: null, excess_l: null }],
      },
    } as never)
    expect(rows?.rows[0]?.note).toMatch(/ a objem po /)
    expect(rows?.rows[0]?.note).not.toContain(' and ')
  })

  it('counts the views of a video in its own words (#457)', () => {
    start()
    for (const count of [1, 3, 345, 52300]) expect(formatViews(count)).not.toContain('view')
  })
})
