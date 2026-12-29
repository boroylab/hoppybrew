/**
 * Recipe ingredients find their supplier product even when the names differ
 * by a harvest year, a size, a form word or diacritics (#39).
 *
 * The recipe says "Citra 2020"; the supplier sells "Citra pelety 2024- 100G".
 * The names below are made up, in the ways shops and recipes really write them.
 */
import { describe, expect, it } from 'vitest'
import { foldName, rankSupplierMatches, type SupplierProductLite } from '@/composables/useSupplierCatalog'

let nextId = 1
const product = (name: string, p: Partial<SupplierProductLite> = {}): SupplierProductLite => ({
  id: nextId++,
  supplier_id: 7,
  name,
  category: 'hop',
  currency: 'EUR',
  in_stock: true,
  price: null,
  ...p,
})
// A shop that writes short names in capitals and gives no package size.
const terse = (name: string, category = 'hop') =>
  product(name, { supplier_id: 1, manufacturer: 'Norse Malt', category, price: 3.1 })
const malt = (name: string, p: Partial<SupplierProductLite> = {}) => product(name, { category: 'fermentable', ...p })

const names = (list: { name: string }[]) => list.map((m) => m.name)
const kinds = (list: { match: { kind: string } }[]) => list.map((m) => m.match.kind)

describe('foldName', () => {
  it('drops case, diacritics, trademark signs, superscripts and punctuation', () => {
    expect(foldName('SLAD MNÍCHOVSKÝ')).toBe('slad mnichovsky')
    expect(foldName('Žatecký poloranný červeňák')).toBe('zatecky poloranny cervenak')
    expect(foldName('Citra pelety 200G 2024 – Zľava týždňa⁸')).toBe('citra pelety 200g 2024 zlava tyzdna')
    expect(foldName('slad NORD CARAMEL® PILS')).toBe('slad nord caramel pils')
  })
})

describe('tolerant matches: near misses that now match', () => {
  it('"Citra 2020" finds Citra of another harvest, and says so', () => {
    const [first] = rankSupplierMatches([product('Citra pelety 2024- 100G', { price: 6.5 })], 'Citra 2020', 'hop')
    expect(first.match.kind).toBe('variety-other-year')
    expect(first.match.recipeYear).toBe(2020)
    expect(first.match.productYear).toBe(2024)
    expect(first.match.reason).toBe('same variety, 2024 harvest (recipe says 2020), in stock, €65.00/kg')
  })

  it('ranks an unstated harvest year with the other years, and leaves out the multipack', () => {
    const got = rankSupplierMatches(
      [
        product('Citra, Simcoe, Amarillo pelety 3 x 100g', { price: 18.5 }),
        product('Citra pelety 2024- 50G', { price: 3.6 }),
        terse('CITRA Pelety'),
        product('Citra pelety 2024- 100G', { price: 6.5 }),
      ],
      'Citra 2020',
      'hop'
    )
    // Within the tier: the lowest price per kg first, no unit price last.
    expect(names(got)).toEqual(['Citra pelety 2024- 100G', 'Citra pelety 2024- 50G', 'CITRA Pelety'])
    expect(kinds(got)).toEqual(['variety-other-year', 'variety-other-year', 'variety-other-year'])
    expect(got[2].match.reason).toBe(
      'same variety, harvest year not given (recipe says 2020), in stock, no unit price'
    )
  })

  it('ranks tolerant matches below the exact and all-words matches', () => {
    const got = rankSupplierMatches(
      [terse('CHINOOK Pelety'), product('CHINOOK 2021 – 100G', { price: 4.2 })],
      'Chinook 2021',
      'hop'
    )
    expect(names(got)).toEqual(['CHINOOK 2021 – 100G', 'CHINOOK Pelety'])
    expect(kinds(got)).toEqual(['exact-name', 'variety-other-year'])
  })

  it('"Magnum 2020" finds Magnum and Hallertau Magnum', () => {
    const got = rankSupplierMatches(
      [product('Hallertau Magnum 2025 – 100G', { price: 2.2 }), terse('MAGNUM Pelety')],
      'Magnum 2020',
      'hop'
    )
    expect(names(got)).toEqual(['Hallertau Magnum 2025 – 100G', 'MAGNUM Pelety'])
  })

  it('reads a plural, a bracketed aside and a slash list', () => {
    expect(
      names(rankSupplierMatches([product('Styrian GOLDING 2023 – 100G')], 'Styrian Goldings', 'hop'))
    ).toEqual(['Styrian GOLDING 2023 – 100G'])
    expect(
      names(
        rankSupplierMatches(
          [product('Columbus / Tomahawk / Zeus pelety  2024 – 100G')],
          'Columbus/Tomahawk/Zeus (CTZ)',
          'hop'
        )
      )
    ).toEqual(['Columbus / Tomahawk / Zeus pelety  2024 – 100G'])
  })

  it('leaves out "malt", "slad" and "malted", and reads words run together', () => {
    const got = rankSupplierMatches([terse('SLAD CARA BODY', 'fermentable')], 'CaraBody Malt', 'malt')
    expect(names(got)).toEqual(['SLAD CARA BODY'])
    expect(got[0].match.reason).toBe('same core name, in stock, no unit price')
    expect(
      names(rankSupplierMatches([malt('SLAD OVSENÝ Naked Oat Malt, lúpaný – 1KG')], 'Oats Malted', 'malt'))
    ).toEqual(['SLAD OVSENÝ Naked Oat Malt, lúpaný – 1KG'])
  })

  it('ignores diacritics in the all-words match too', () => {
    const got = rankSupplierMatches(
      [terse('SLAD DEXTRÍNOVÝ', 'fermentable'), product('Sládek 2021 – 100G', { price: 2.8 })],
      'Sladek 2021',
      'hop'
    )
    expect(names(got)).toEqual(['Sládek 2021 – 100G'])
    expect(got[0].match.kind).toBe('exact-name')
    expect(kinds(rankSupplierMatches([terse('SLAD DEXTRÍNOVÝ', 'fermentable')], 'Dextrin', 'malt'))).toEqual([
      'name',
    ])
  })
})

describe('tolerant matches: pairs that must not match', () => {
  it('a number in the recipe is not part of a package size', () => {
    const got = rankSupplierMatches(
      [malt('Nord Caramel HELL – 500G'), malt('slad NORD CARAMEL® PILS 500G')],
      'Caramel 50',
      'malt'
    )
    expect(got).toEqual([])
  })

  it('a generic word alone is not enough', () => {
    // "Pale Malt" is a common recipe name, and "SLAD CARAMEL PALE" a product of another kind.
    expect(rankSupplierMatches([malt('SLAD CARAMEL PALE')], 'Pale Malt', 'malt')).toEqual([])
    expect(
      rankSupplierMatches([terse('SLAD CARAMEL PALE', 'fermentable')], 'Pale Crystal Malt', 'malt')
    ).toEqual([])
    expect(rankSupplierMatches([malt('Nord Caramel HELL – 1kg')], 'Caramel 30', 'malt')).toEqual([])
  })

  it('every core word must match, not just one', () => {
    expect(
      rankSupplierMatches(
        [
          product('Hallertau Magnum 2025 – 100G'),
          product('Hallertauer Tradition 2022 – 50G'),
          terse('HALLERTAU BLANC Pelety'),
        ],
        'Hallertauer Mittelfrueh',
        'hop'
      )
    ).toEqual([])
    expect(
      rankSupplierMatches(
        [terse('HALLERTAU BLANC Pelety'), product('Hallertau Magnum 2025 – 100G')],
        'Pacific Hallertau (aka Pacifica)',
        'hop'
      )
    ).toEqual([])
    expect(
      rankSupplierMatches([product('East Kent Golding EKG pelety 2025 – 100G')], 'Styrian Goldings', 'hop')
    ).toEqual([])
    expect(
      rankSupplierMatches([malt('slad NORD MUNICH Mníchovský či Bavorský 1kg')], 'Munich Light', 'malt')
    ).toEqual([])
  })
})
