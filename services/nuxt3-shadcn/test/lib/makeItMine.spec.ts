/** "Make it mine" worked out in the browser: amounts, parcels, the version and what to buy. */
import { describe, expect, it } from 'vitest'
import { alphaFactor, fromShelf, onShelf, partAmount, toBuy, yeastAmount } from '@/lib/makeItMine/amounts'
import { deliveryDraft, deliveryLines, deliveryOf, deliveryProblem } from '@/lib/makeItMine/delivery'
import { feeFor, leftOut, packsFor, waysToBuy } from '@/lib/makeItMine/shops'
import type { Choices } from '@/lib/makeItMine/types'
import { draftOf, resolve, saveBody, shoppingOf } from '@/lib/makeItMine/version'
import { amountText, optionText, packsText, stateOf, tooMuch } from '@/lib/makeItMine/words'
import { WRITE_SCHEMA } from '@/composables/recipeIngredientEditor'
import { WRITE_SCHEMA_KEYS } from '@/composables/writePayload'
import brewery from '../fixtures/brewery.json'
import { NOW, examplePlan, offer } from '../fixtures/makeItMine'

const choose = (over: Partial<Choices> = {}): Choices => ({ litres: 20, needs: {}, shops: [1, 2], packs: {}, ...over })
const part = (plan: ReturnType<typeof examplePlan>, need: number, option = 0) => [plan.needs[need], plan.needs[need].options[option].parts[0]] as const
const version = (plan = examplePlan(), choices = choose(), key = 0) => {
  const buying = waysToBuy(plan, choices)[key]?.buying ?? null
  const resolved = resolve(plan, choices, buying)
  return { plan, choices, buying, resolved, draft: draftOf(plan, choices, resolved), shopping: shoppingOf(resolved, buying) }
}

describe('amounts', () => {
  it('follow the size, and the factor of a replacement', () => {
    const plan = examplePlan()
    expect(partAmount(plan, choose({ litres: 40 }), ...part(plan, 0))).toBeCloseTo(8)
    expect(partAmount(plan, choose(), ...part(plan, 1, 1))).toBeCloseTo(0.33)
  })

  it('weigh a bittering hop by the alpha of its pack, a late one as it is', () => {
    const plan = examplePlan()
    // 20 g at 12% is 16 g at 15%; the 10 g at five minutes stay.
    expect(partAmount(plan, choose(), ...part(plan, 3), offer(1, { alpha: 15 }))).toBeCloseTo(26)
    expect(alphaFactor({ use: 'Boil', time: 60, alpha: 12 }, 1)).toBe(2.5)
    // In the kettle for the whole boil.
    expect(alphaFactor({ use: 'First Wort', time: null, alpha: 12 }, 6)).toBe(2)
    expect(alphaFactor({ use: 'First Wort', time: 20, alpha: 12 }, 6)).toBe(1)
    expect(alphaFactor({ use: 'Dry Hop', time: 4320, alpha: 12 }, 6)).toBe(1)
  })

  it('take the yeast from the calculator: twice as much for a lager (#261)', () => {
    const plan = examplePlan()
    const [need, abbey] = part(plan, 4)
    const grams = (over = {}) => yeastAmount(plan, choose(over), need, abbey, false)
    expect(grams()).toBeCloseTo(10.68)
    // Most dry lager yeasts work up to 18 °C.
    plan.groups['yeast:abbey'].temp_high = 18
    expect(grams()).toBeCloseTo(21.36)
    // One the table does not know, that the recipe calls a lager.
    plan.groups['yeast:abbey'].temp_high = null
    expect(grams()).toBeCloseTo(10.68)
    plan.recipe.yeasts![0].type = 'Lager'
    expect(grams()).toBeCloseTo(21.36)
    // Nothing to count from.
    plan.dry_yeast_g_per_l = null
    expect(grams()).toBeNull()
  })

  it('count liquid yeast in whole packs of the same calculation (#299)', () => {
    const plan = examplePlan()
    const [need, abbey] = part(plan, 4)
    const packs = (over = {}) => yeastAmount(plan, choose(over), need, abbey, true)
    // 0.0929 packs a litre: 20 L is 1.86.
    expect([packs({ litres: 10 }), packs(), packs({ litres: 50 })]).toEqual([1, 2, 5])
    plan.recipe.yeasts![0].type = 'Lager'
    expect(packs()).toBe(4)
    // One pack, for the brewer who makes a starter.
    expect(packs({ needs: { y1: { share: 1 / 4 } } })).toBe(1)
    expect(packs({ litres: 60, needs: { y1: { share: 1 / 4 } } })).toBe(3)
    plan.liquid_yeast_packs_per_l = null
    expect(packs()).toBeNull()
  })

  it('a replacement brings its own kind of yeast', () => {
    const plan = examplePlan()
    plan.recipe.yeasts![0].type = 'Lager'
    plan.groups['yeast:warm'] = { ...plan.groups['yeast:abbey'], key: 'warm', name: 'Clean ale' }
    plan.needs[4].options.push({ id: 'warm', fit: 'makeshift', note: null, parts: [{ group: 'yeast:warm', factor: 1 }] })
    const { draft } = version(plan, choose({ needs: { y1: { option: 'warm' } } }))
    expect(draft.yeasts[0]).toMatchObject({ name: 'Clean ale', type: 'Ale', amount: 10.7 })
  })

  it('honey malt is a malt, and honey is a sugar (#377)', () => {
    const plan = examplePlan()
    const malt = plan.needs[0].options[0].parts[0].group
    const typeOf = (name: string) => {
      plan.groups.other = { ...plan.groups[malt], key: 'other', name }
      plan.needs[0].options.push({ id: name, fit: 'makeshift', note: null, parts: [{ group: 'other', factor: 1 }] })
      return version(plan, choose({ needs: { [plan.needs[0].id]: { option: name } } })).draft.fermentables[0].type
    }
    expect(typeOf('Honey malt')).toBe('Grain')
    expect(typeOf('Honey')).toBe('Sugar')
  })

  it('buy the full amount until the brewer takes some from the shelf', () => {
    const plan = examplePlan()
    const [need, malt] = part(plan, 0)
    expect(toBuy(plan, choose(), need, malt)).toBe(4)
    const taken = fromShelf(plan, choose(), need, need.options[0])!
    expect(taken).toEqual({ option: 'same', shelf: { 'fermentable:pilsner': 1.5 } })
    const choices = choose({ needs: { f1: taken } })
    expect(toBuy(plan, choices, need, malt)).toBe(2.5)
    expect(onShelf(plan, choices, 'fermentable:pilsner')).toBe(0)
    expect(onShelf(plan, choices, 'fermentable:pilsner', 'f1')).toBe(1.5)
    expect(fromShelf(plan, choose(), plan.needs[1], plan.needs[1].options[0])).toBeNull()
  })
})

describe('packs and parcels', () => {
  it('buys whole packs, and tenths of a kilo of what is weighed out', () => {
    expect(packsFor(offer(1), 3.2)).toBe(4)
    // 20 g short of 3 kg is still 3 kg.
    expect(packsFor(offer(1), 3.02)).toBe(3)
    expect(packsFor(offer(1, { loose: true }), 3.21)).toBe(3.3)
    // Acidulated malt as an addition, in grams.
    expect(packsFor(offer(1, { loose: true, pack: 1000 }), 170)).toBe(0.2)
    expect(packsFor(offer(1), null)).toBe(1)
    expect(packsFor(offer(1), 0)).toBe(0)
  })

  it('splits what is too heavy, and knows when delivery is free or unknown', () => {
    const [first, second, third] = examplePlan().shops
    expect(feeFor(first, 4, 4, 20)).toEqual({ count: 1, fee: 4 })
    expect(feeFor(first, 12, 12, 40)).toEqual({ count: 2, fee: 10 })
    expect(feeFor(first, 12, 12, 100)).toEqual({ count: 2, fee: 0 })
    expect(feeFor(second, 300, 300, 40)).toEqual({ count: 1, fee: 6 })
    expect(feeFor({ ...second, delivery: { ...second.delivery!, malt_max_kg: 8 } }, 12, 11, 40)).toEqual({ count: 2, fee: 12 })
    expect(feeFor(third, 4, 4, 20)).toEqual({ count: 1, fee: null })
  })

  it('keeps the original where it can, and offers one shop and the lowest price beside it', () => {
    const ways = waysToBuy(examplePlan(), choose())
    expect(ways.map(({ key }) => key)).toEqual(['like', 'one'])
    const [like, one] = ways.map(({ buying }) => buying)
    expect(like.picked.f2).toBe('same')
    expect(like.parcels.map(({ shop }) => shop.id)).toEqual([1, 2])
    expect(one.picked.f2).toBe('caramel-dark')
    // 4 malts, a caramel, a hop, a yeast: 8 + 2.80 + 3.50 + 4, in a parcel of more than 5 kg.
    expect(one).toMatchObject({ goods: 18.3, fee: 5, sum: 23.3, missing: [], unknownFee: false })
  })

  /** A pale ale malt: Pilsner malt costs least, Maris Otter is nearest, and the malt itself is in shop 2. */
  const paleAle = () => {
    const plan = examplePlan()
    const malt = (key: string, shop: number, price: number) => {
      plan.groups[`fermentable:${key}`] = { ...plan.groups['fermentable:pilsner'], key, name: key, stock: [], offers: [offer(shop, { price })] }
      return { id: key, fit: 'close' as const, note: null, parts: [{ group: `fermentable:${key}`, factor: 1 }] }
    }
    const [own, ...swaps] = [malt('pale-ale', 2, 3.4), malt('maris-otter', 1, 3), malt('pilsner', 1, 1.5)]
    plan.needs = [{ ...plan.needs[0], options: [{ ...own, fit: 'same' }, ...swaps] }]
    return plan
  }

  it('takes the nearest replacement, not the cheapest, to stay close to the original (#348)', () => {
    const picked = (shops: number[]) => waysToBuy(paleAle(), choose({ shops })).map(({ key, buying }) => [key, buying.picked.f1])
    expect(picked([1])).toEqual([['like', 'maris-otter'], ['cheap', 'pilsner']])
  })

  it('stays as close for a big brew as for a small one', () => {
    // 20 kg cost EUR 38 more than the cheap malt, and it is the same shop.
    for (const litres of [20, 100]) {
      const plan = paleAle()
      plan.groups['fermentable:pilsner'].offers = [offer(2, { price: 1.5 })]
      expect(waysToBuy(plan, choose({ litres, shops: [2] }))[0].buying.picked.f1).toBe('pale-ale')
    }
  })

  it('names what no shop has, and never the sugar', () => {
    const [{ buying }] = waysToBuy(examplePlan(), choose({ shops: [2] }))
    expect(buying.missing).toEqual(['h1', 'y1'])
    expect(waysToBuy(examplePlan(), choose({ shops: [] }))[0].buying.parcels).toEqual([])
  })

  it('uses old stock only for the lowest price', () => {
    const plan = examplePlan()
    plan.groups['hop:magnum'].offers.push(offer(1, { name: 'Magnum 2022', pack: 50, weight_kg: 0.05, price: 1, old: true, harvest_year: 2022 }))
    const ways = waysToBuy(plan, choose({ shops: [1] }))
    expect(ways.map(({ key, buying }) => [key, buying.old])).toEqual([['like', 0], ['cheap', 1]])
  })

  it('says why a shop is left out', () => {
    const plan = examplePlan()
    const [first, , third] = plan.shops
    expect(leftOut(plan, first, null, NOW)).toBeNull()
    expect(leftOut(plan, third, null, NOW)).toBe('Its delivery prices are not entered')
    expect(leftOut(plan, { ...first, prices_from: null }, null, NOW)).toBe('Its prices were never read')
    expect(leftOut(plan, { ...first, country_code: 'SK', delivers_to: ['SK'] }, 'AT', NOW)).toBe('Does not deliver to you')
    expect(leftOut(plan, { ...first, country_code: 'SK', delivers_to: null }, 'AT', NOW)).toBeNull()
    expect(leftOut(plan, { ...first, prices_from: '2026-09-01T12:00:00Z' }, null, NOW)).toBe('Its prices are 110 days old')
    for (const group of Object.values(plan.groups)) for (const one of group.offers) one.price = null
    expect(leftOut(plan, first, null, NOW)).toBe('Its prices are not known')
  })
})

describe('the version', () => {
  it('keeps the rows of what stays and rewrites what is replaced', () => {
    const { draft } = version(examplePlan(), choose({ litres: 40, needs: { f2: { option: 'caramel-dark' } } }))
    expect(draft.fermentables[0]).toMatchObject({ name: 'Pilsner Malt', amount: 8, yield_: 80 })
    expect(draft.fermentables[0]).not.toHaveProperty('id')
    expect(draft.fermentables[1]).toMatchObject({ name: 'Dark caramel malt', amount: 0.66, yield_: 80, notes: 'Bought as: Caramel 300 1 kg' })
    // A sugar without a yield would count for nothing.
    expect(draft.fermentables[2]).toMatchObject({ name: 'Table Sugar', yield_: 100 })
    expect(draft.hops.map(({ amount, alpha }) => [amount, alpha])).toEqual([[32, 15], [20, 15]])
    expect(draft.yeasts).toEqual([expect.objectContaining({ form: 'Dry', amount: 21.4, amount_is_weight: true })])
  })

  it('says one amount of liquid yeast on the page, in the recipe and on the list (#299)', () => {
    const plan = examplePlan()
    Object.assign(plan.recipe.yeasts![0], { form: 'Liquid', type: 'Lager', amount: 1 })
    const amounts = () => {
      const { resolved, draft, shopping } = version(plan, choose())
      const [{ liquid, amount }] = resolved[4].parts
      const listed = shopping.find(({ category }) => category === 'yeast')
      return [liquid, amount, draft.yeasts[0], listed?.quantity, listed?.unit]
    }
    const four = expect.objectContaining({ form: 'Liquid', amount: 4, amount_is_weight: false })
    // No shop sells it.
    plan.groups['yeast:abbey'].offers = []
    expect(amounts()).toEqual([true, 4, four, 4, 'pkg'])
    // A shop does.
    plan.groups['yeast:abbey'].offers = [offer(1, { name: 'Liquid lager', liquid: true, price: 9 })]
    expect(amounts()).toEqual([true, 4, four, 4, 'pkg'])
    // Two packs on the shelf.
    plan.groups['yeast:abbey'].offers = []
    plan.groups['yeast:abbey'].stock = [{ stock_item_id: 71, name: 'Lager', amount: 2, unit: 'pkg', best_before: null }]
    expect(fromShelf(plan, choose(), plan.needs[4], plan.needs[4].options[0])?.shelf).toEqual({ 'yeast:abbey': 2 })
  })

  it('links the bag when all of it is from the shelf', () => {
    const plan = examplePlan()
    const { draft, resolved } = version(plan, choose({ litres: 5, needs: { f1: { option: 'same', shelf: { 'fermentable:pilsner': 1 } } } }))
    expect(draft.fermentables[0]).toMatchObject({ amount: 1, stock_item_id: 70 })
    expect(stateOf(resolved[0])).toBe('shelf')
  })

  it('sends only what the server takes, of a recipe as the server gives it', () => {
    const plan = structuredClone(brewery['/recipes/1/make-it-mine']) as unknown as ReturnType<typeof examplePlan>
    expect(plan.recipe.fermentables![0]).toHaveProperty('add_after_boil')
    const { draft } = version(plan)
    for (const kind of ['fermentable', 'hop', 'yeast', 'misc'] as const)
      for (const row of draft[`${kind}s`]) expect(WRITE_SCHEMA_KEYS[WRITE_SCHEMA[kind]]).toEqual(expect.arrayContaining(Object.keys(row)))
    expect([draft.fermentables.length, draft.hops.length]).toEqual([3, 3])
  })

  it('lists every pack, a line per delivery, the sugar and what is missing', () => {
    const { shopping, plan, choices, draft } = version(examplePlan(), choose({ shops: [1], needs: { f2: { option: 'same' } } }))
    expect(shopping.map(({ name, quantity, unit }) => [name, quantity, unit])).toEqual([
      ['Pilsner 1 kg', 4, 'pkg'], ['Magnum 50 g', 1, 'pkg'], ['Abbey 11 g', 1, 'pkg'],
      ['Delivery from Example Homebrew Shop', 1, null], ['Special B', 0.3, 'kg'], ['Table Sugar', 0.4, 'kg'],
    ])
    expect(shopping.at(-1)!.notes).toBe('From the supermarket.')
    expect(saveBody(plan, { ...choices, litres: 40 }, draft, shopping, ' Mine ', 3)).toMatchObject({ name: 'Mine', batch_size: 40, boil_size: 50, equipment_id: 3 })
  })
})

describe('the words', () => {
  it('say amounts the way they are weighed', () => {
    expect([amountText(0.33, 'kg'), amountText(3.071, 'kg'), amountText(5.55, 'g'), amountText(1, 'pkg'), amountText(null, 'g')]).toEqual(['330 g', '3.07 kg', '5.5 g', '1 pack', ''])
    expect(packsText({ offer: offer(1), packs: 3 }, 'kg')).toBe('3 × 1 kg')
    expect(packsText({ offer: offer(1, { loose: true }), packs: 3.3 }, 'kg')).toBe('3.3 kg')
  })

  it('say where each line comes from', () => {
    expect(version().resolved.map(stateOf)).toEqual(['same', 'same', 'grocery', 'same', 'same'])
    expect(version(examplePlan(), choose(), 1).resolved.map(stateOf)).toEqual(['same', 'close', 'grocery', 'same', 'same'])
    expect(version(examplePlan(), choose({ shops: [2] })).resolved.map(stateOf)).toEqual(['same', 'same', 'grocery', 'missing', 'missing'])
    const plan = examplePlan()
    expect(optionText(plan, [1], plan.needs[1].options[0], 'Special B')).toBe('Special B, not in your shops')
    expect(optionText(plan, [1], plan.needs[1].options[1], 'Special B')).toBe('Dark caramel malt, close')
  })

  it('say why nothing is bought of what a shop does have', () => {
    const said = (change: (plan: ReturnType<typeof examplePlan>) => void, key = 0, shops = [1, 2]) => {
      const plan = examplePlan()
      plan.needs[1].options.pop()
      change(plan)
      const { resolved, shopping } = version(plan, choose({ shops }), key)
      return [stateOf(resolved[1]), resolved[1].why.join(' '), shopping.find(({ name }) => name === 'Special B')?.notes]
    }
    const special = (over: object) => (plan: ReturnType<typeof examplePlan>) => Object.assign(plan.groups['fermentable:special-b'].offers[0], over)
    const none = 'None of the shops you chose sells it.'
    expect(said(special({}), 0, [1])).toEqual(['missing', '', none])
    for (const [over, why] of [
      [{ in_stock: false }, 'Sold out at Second Example Shop.'],
      [{ price: null }, 'No price known at Second Example Shop.'],
      [{ old: true }, 'Only old stock at Second Example Shop.'],
      [{ pack: null }, 'The size of the pack is not clear at Second Example Shop.'],
    ] as const) expect(said(special(over))).toEqual(['unbought', why, why])
    // All from one shop: the other one has it.
    const elsewhere = 'Sold by Second Example Shop, but not in this way to buy.'
    expect(said(special({}), 1)).toEqual(['unbought', elsewhere, elsewhere])
    // The table does not have it, so nobody looked.
    expect(said((plan) => { Object.assign(plan.groups['fermentable:special-b'], { known: false, offers: [] }) })).toEqual([
      'unknown', '', 'HoppyBrew does not know this one, so it cannot look for it.',
    ])
  })

  it('warn when a replacement is too much of the malt', () => {
    expect(tooMuch(version(examplePlan(), choose(), 1).resolved)).toEqual(['Dark caramel malt is 7% of the malt. More than 5% is a lot.'])
    expect(tooMuch(version().resolved)).toEqual([])
  })
})

describe('delivery prices', () => {
  const rows = (...pairs: [string, string][]) => ({ rows: pairs.map(([weight, price]) => ({ weight, price })), freeFrom: '', maltMax: '' })

  it('go in and out as they were', () => {
    const [{ delivery }] = examplePlan().shops
    expect(deliveryOf(deliveryDraft(delivery))).toEqual(delivery)
    expect(deliveryOf(deliveryDraft(null))).toBeNull()
    expect(deliveryOf(rows(['', '9,90'], ['5', '4']))).toEqual({ tiers: [{ up_to_kg: 5, price: 4 }, { up_to_kg: null, price: 9.9 }], free_from: null, malt_max_kg: null })
  })

  it('say what is wrong', () => {
    expect(deliveryProblem(rows(['', '']))).toBeNull()
    expect(deliveryProblem(rows(['5', '']))).toBe('A weight has no price.')
    expect(deliveryProblem(rows(['0', '4']))).toBe('A weight must be more than 0 kg.')
    expect(deliveryProblem(rows(['5', '4'], ['5.0', '6']))).toBe('Two prices have the same weight.')
    expect(deliveryProblem(rows(['', '4'], ['', '6']))).toBe('Only one price can be without a weight.')
    expect(deliveryProblem({ ...rows(['', '']), freeFrom: '50' })).toBe('Enter what a parcel costs too.')
    expect(deliveryProblem({ ...rows(['', '4']), maltMax: 'eight' })).toBe('Leave a box empty, or type a number above 0.')
  })

  it('read as lines', () => {
    const money = (value: number) => `€${value.toFixed(2)}`
    expect(deliveryLines({ tiers: [{ up_to_kg: 5, price: 4 }, { up_to_kg: null, price: 7 }], free_from: 100, malt_max_kg: 8 }, money)).toEqual([
      'Up to 5 kg: €4.00', 'Heavier: €7.00', 'Free from €100.00', 'At most 8 kg of malt in a parcel',
    ])
    expect(deliveryLines({ tiers: [{ up_to_kg: null, price: 7 }], free_from: null, malt_max_kg: null }, money)).toEqual(['€7.00 a parcel'])
  })
})

describe('an addition, as the server sends it', () => {
  const withSalt = () => {
    const plan = examplePlan()
    plan.recipe.miscs = [{
      id: 9, recipe_id: 7, name: 'Epsom salt', type: 'Water Agent', use: 'Mash', time: 60, amount: 0.15, amount_is_weight: true,
      display_amount: null, batch_size: 20, stock_item_id: null, unit: 'g',
    }] as unknown as typeof plan.recipe.miscs
    plan.groups['misc:epsom'] = { ...plan.groups['hop:magnum'], kind: 'misc', key: 'epsom', name: 'Epsom salt', alpha: null, offers: [], grocery: true }
    plan.needs.push({ id: 'm1', kind: 'misc', name: 'Epsom salt', sure: true, lines: [9], options: [{ id: 'same', fit: 'same', note: null, parts: [{ group: 'misc:epsom', factor: 1 }] }] })
    return plan
  }

  it('keeps 0.15 g as 0.15 g', () => {
    const { draft, shopping } = version(withSalt())
    expect(draft.miscs[0]).toMatchObject({ name: 'Epsom salt', amount: 0.15, amount_is_weight: true })
    // The list rounds to a tenth of a gram.
    expect(shopping.find((row) => row.name === 'Epsom salt')?.quantity).toBe(0.2)
  })

  it('counts tablets by the size of the brew too', () => {
    const plan = withSalt()
    Object.assign(plan.recipe.miscs![0], { name: 'Clearing tablet', amount: 1, amount_is_weight: false, display_amount: '1 item', unit: 'item' })
    expect(version(plan, choose({ litres: 50 })).draft.miscs[0]).toMatchObject({ amount: 2.5, amount_is_weight: false, display_amount: '2.5 items' })
  })

  it('sends back only what the server takes: `unit` is its own answer', () => {
    expect(Object.keys(version(withSalt()).draft.miscs[0]).sort()).toEqual(['amount', 'amount_is_weight', 'batch_size', 'name', 'time', 'type', 'use'])
  })

  it('buys nothing for a part of a gram the shelf seems to miss', () => {
    // 4 kg for 23 L is 3.47826 kg for 20 L; 3.478 kg came off the shelf, and a whole kilo was bought for the rest.
    const plan = examplePlan()
    Object.assign(plan.recipe, { batch_size: 23 })
    plan.groups['fermentable:pilsner'].stock[0].amount = 50
    const choices = choose()
    choices.needs.f1 = fromShelf(plan, choices, plan.needs[0], plan.needs[0].options[0])!
    const names = (chosen: Choices) => version(plan, chosen).buying!.parcels.flatMap(({ lines }) => lines.map(({ offer: one }) => one.name))
    expect(names(choose())).toContain('Pilsner 1 kg')
    expect(names(choices)).not.toContain('Pilsner 1 kg')
    // Typed as 3.4 kg: 2 % less, the same as for a pack.
    expect(names({ ...choices, needs: { f1: { shelf: { 'fermentable:pilsner': 3.4 } } } })).not.toContain('Pilsner 1 kg')
    expect(names({ ...choices, needs: { f1: { shelf: { 'fermentable:pilsner': 3 } } } })).toContain('Pilsner 1 kg')
  })

  it('does not put a kilo on the list for the last gram of what the supermarket has', () => {
    const plan = examplePlan()
    Object.assign(plan.recipe, { batch_size: 23 })
    plan.groups['fermentable:sugar'].stock = [{ stock_item_id: 73, name: 'Sugar', amount: 5, unit: 'kg', best_before: null }]
    const sugar = plan.needs.find(({ options }) => options[0].parts[0].group === 'fermentable:sugar')!
    const listed = (choices: Choices) => version(plan, choices).shopping.filter(({ name }) => name === sugar.name).map(({ quantity }) => quantity)
    expect(listed(choose())).toEqual([0.35])
    expect(listed(choose({ needs: { [sugar.id]: fromShelf(plan, choose(), sugar, sugar.options[0])! } }))).toEqual([])
    // 0.4 kg for 23 L is 3.5 g for 0.2 L.
    expect(listed(choose({ litres: 0.2 }))).toEqual([0.01])
  })

  const withAcid = (unit = 'ml') => {
    const plan = withSalt()
    Object.assign(plan.recipe.miscs![0], { name: 'Lactic acid', amount: 6.5, amount_is_weight: unit === 'g', unit })
    Object.assign(plan.groups['misc:epsom'], { name: 'Lactic acid', unit, grocery: false, offers: [offer(1, { name: 'Acid 250 ml', pack: 250, price: 5, weight_kg: 0.3 })] })
    plan.groups['misc:sour'] = { ...plan.groups['misc:epsom'], key: 'sour', name: 'Acidulated malt', unit: 'g', offers: [] }
    plan.groups['misc:salty'] = { ...plan.groups['misc:sour'], key: 'salty', name: 'Solution 33 %', unit: 'ml' }
    plan.needs.at(-1)!.options.push(
      { id: 'sour', fit: 'makeshift', note: 'About 1 % of the malt.', parts: [{ group: 'misc:sour', factor: null }] },
      { id: 'salty', fit: 'close', note: null, parts: [{ group: 'misc:salty', factor: 1.733 }] }
    )
    return plan
  }

  it('keeps 6.5 ml of acid as 6.5 ml (#375)', () => {
    const { resolved, buying, draft } = version(withAcid(), choose({ litres: 40 }))
    expect(draft.miscs[0]).toMatchObject({ name: 'Lactic acid', amount: 13, amount_is_weight: false })
    const line = buying!.parcels.flatMap(({ lines }) => lines).find(({ offer: one }) => one.name === 'Acid 250 ml')!
    expect([amountText(resolved.at(-1)!.parts[0].amount, 'ml'), packsText(line, 'ml')]).toEqual(['13 ml', '1 × 250 ml'])
    expect(version(withAcid('g')).draft.miscs[0]).toMatchObject({ amount: 6.5, amount_is_weight: true })
  })

  it('has no amount for a replacement nobody can work out (#375)', () => {
    const { resolved, draft, shopping } = version(withAcid(), choose({ needs: { m1: { option: 'sour' } } }))
    expect(resolved.at(-1)!.parts[0].amount).toBeNull()
    expect(draft.miscs[0]).toMatchObject({ name: 'Acidulated malt', amount: null, amount_is_weight: null, notes: 'About 1 % of the malt.' })
    expect(shopping.at(-1)).toMatchObject({ name: 'Acidulated malt', quantity: 1, unit: 'pkg' })
  })

  it('works a solution out in millilitres (#387)', () => {
    const plan = withAcid('g')
    plan.recipe.miscs![0].amount = 5
    // 5 g x 0.755 of the salt / 33 % / 1.32 g per ml.
    expect(version(plan, choose({ needs: { m1: { option: 'salty' } } })).draft.miscs[0]).toMatchObject({ name: 'Solution 33 %', amount: 8.67, amount_is_weight: false })
  })
})
