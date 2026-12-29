import { describe, expect, it } from 'vitest'
import { matchesSearch } from '@/lib/search'
import { filterStockItems } from '@/composables/inventoryManage'
import { filterWantedItems } from '@/composables/shoppingList'

describe('a search box', () => {
  it('finds a name with accents typed without them, and the other way round', () => {
    expect(matchesSearch('zatec', ['Žatecký poloraný červeňák'])).toBe(true)
    expect(matchesSearch('Žatec', ['Zatecky polorany'])).toBe(true)
    expect(matchesSearch(' SLAD ', ['Plzeňský slad'])).toBe(true)
    expect(matchesSearch('citra', ['Žatecký', null, undefined])).toBe(false)
  })

  it('does so for the stock and the shopping list', () => {
    expect(filterStockItems([{ name: 'Mníchovský slad' }, { name: 'Citra' }] as never, 'mnichovsky')).toHaveLength(1)
    expect(filterWantedItems([{ product_name: 'Žatecký červeňák' }, { custom_name: 'Citra' }] as never, 'zatecky')).toHaveLength(1)
  })
})
