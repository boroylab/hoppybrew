/** Make it mine in Slovak and Czech: no English word is left on the page. */
import { readFileSync } from 'node:fs'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { collectTexts } from '@/scripts/translations.mjs'
import { examplePlan } from '../fixtures/makeItMine'

/** The words of a line are looked up when their module is read. */
async function inLanguage(code: 'sk' | 'cs') {
  vi.resetModules()
  const { setLanguage } = await import('@/lib/translate')
  setLanguage(code, JSON.parse(readFileSync(`public/locales/${code}.json`, 'utf8')))
  return { ...(await import('@/lib/makeItMine/words')), ...(await import('@/composables/supplierPage')), ...(await import('@/composables/shoppingList')) }
}
afterEach(() => vi.resetModules())

/** Munich malt instead of the recipe's caramel malt. */
const swapped = () => {
  const plan = examplePlan()
  const option = plan.needs.flatMap(({ options }) => options).find(({ fit }) => fit !== 'same')!
  return { plan, option: { ...option, fit: 'close' as const }, group: plan.groups[option.parts[0].group] }
}

describe('Make it mine in another language', () => {
  it('says how near a replacement is, and what it is', async () => {
    const { plan, option, group } = swapped()
    Object.assign(group, { kind: 'fermentable', name: 'Honey (10 EBC)', stock: [], offers: [], grocery: false })
    const sk = await inLanguage('sk')
    expect(sk.optionText(plan, [], option, 'x')).toMatch(/^Med, podobné, /)
    expect(sk.optionText(plan, [], { ...option, fit: 'makeshift' }, 'x')).toMatch(/^Med, núdzová náhrada, /)
    const cs = await inLanguage('cs')
    expect(cs.optionText(plan, [], { ...option, fit: 'makeshift' }, 'x')).toMatch(/^Med, nouzová náhrada, /)
  })

  it('leaves the name of a hop alone', async () => {
    const { shownName } = await inLanguage('sk')
    expect(shownName({ kind: 'hop', name: 'Honey' })).toBe('Honey')
    expect(shownName({ kind: 'misc', name: 'Honey' })).toBe('Med')
  })

  it('has the names and the notes of the server\'s table', async () => {
    const notes = [...collectTexts()].filter(([, files]) => [...files].some((file) => file.endsWith('equivalents.json'))).map(([text]) => text)
    expect(notes.length).toBeGreaterThan(800)
    const sk = await inLanguage('sk')
    expect(sk.shownName({ kind: 'fermentable', name: 'Pilsner malt (2-5 EBC)' })).toBe('Plzenský slad')
    const { tx } = await import('@/lib/translate')
    expect(notes).toContain('Paler and more neutral.')
    expect(tx('Paler and more neutral.')).toBe('Svetlejší a neutrálnejší.')
  }, 30_000) // reads every source file

  it('writes amounts and packs as the language does', async () => {
    const { amountText, packsText } = await inLanguage('sk')
    expect([amountText(1, 'pkg'), amountText(2, 'pkg'), amountText(5, 'pkg'), amountText(3.07, 'kg'), amountText(6.5, 'ml')])
      .toEqual(['1 balenie', '2 balenia', '5 balení', '3,07 kg', '6,5 ml'])
    const offer = { ...swapped().plan.groups['yeast:abbey'].offers[0], loose: false, liquid: false, pack: 11.5 }
    expect(packsText({ offer, packs: 2 }, 'g')).toBe('2 × 11,5 g')
  })

  it('joins two counts with its own "and"', async () => {
    const impact = { products: 3, scraper_logs: 0, price_records: 0, stock_items: 0, orders: 0, shopping_items: 0, is_active: true }
    expect((await inLanguage('sk')).supplierDeleteSummary(impact as never).takes).toBe('3 produkty a 0 záznamov o načítaní')
    expect((await inLanguage('cs')).supplierDeleteSummary(impact as never).takes).toBe('3 produkty a 0 záznamů o načítání')
  })

  it('says on the shopping list what a line is for', async () => {
    const { wantedReason } = await inLanguage('sk')
    expect(wantedReason({ reason: 'For House Pale', recipe_id: 4 })).toBe('Na recept: House Pale')
    expect(wantedReason({ reason: 'Batch planning - House Pale (#7)' })).toBe('Plánovanie várky: House Pale (#7)')
    // The brewer's own words stay.
    expect(wantedReason({ reason: 'For Friday' })).toBe('For Friday')
    expect(wantedReason({})).toBe('')
  })
})
