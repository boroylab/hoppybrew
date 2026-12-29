/** The Products page's choices, its address and its answers (#416). */
import { flushPromises } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const browseCatalogue = vi.fn()
vi.mock('@/composables/useSupplierProducts', () => ({ useSupplierProducts: () => ({ browseCatalogue }) }))

const { catalogueParams, catalogueRoute, choicesFromRoute, forgetCatalogue, useCatalogue } = await import('@/composables/useCatalogue')

const answer = (total: number, shown = total) => ({
  total, answers: total, tree: { version: 1, categories: [], tags: [] },
  products: Array.from({ length: shown }, (_, id) => ({ id })),
})

beforeEach(() => {
  forgetCatalogue()
  browseCatalogue.mockReset().mockResolvedValue(answer(3))
})

describe('the address', () => {
  it('keeps every choice, and only what is not as usual', () => {
    const query = { q: 'citra', supplier: '4', group: 'ingredients', sub: 'hops', tags: 'pellets,aroma', priced: '1', stock: '1', gone: '1', sort: 'price', shown: '120' }
    const { choices, shown } = choicesFromRoute(query)
    expect(catalogueRoute(choices, shown)).toEqual(query)
    const usual = choicesFromRoute({})
    expect(catalogueRoute(usual.choices, usual.shown)).toEqual({})
    expect(String(catalogueParams(usual.choices))).toBe('')
  })

  it('asks for the part of a category, not both', () => {
    const { choices } = choicesFromRoute({ group: 'ingredients', sub: 'hops', tags: 'a,b' })
    expect(String(catalogueParams(choices))).toBe('subcategory=hops&tag=a&tag=b')
  })

  it('still reads the links of earlier versions', () => {
    expect(choicesFromRoute({ search: 'saaz', availability: 'in_stock' }).choices).toMatchObject({ typed: 'saaz', inStock: true })
    expect(choicesFromRoute({ availability: 'gone' }).choices.gone).toBe(true)
  })

  it('takes no nonsense from a link', () => {
    const { choices, shown } = choicesFromRoute({ supplier: 'x', sort: 'magic', shown: '99999', tags: ',a,,a' })
    expect(choices).toMatchObject({ shop: '', sort: 'shops', tags: ['a'] })
    expect(shown).toBe(600)
    expect(choicesFromRoute({ shown: '-5' }).shown).toBe(60)
  })
})

describe('useCatalogue', () => {
  it('asks once for several choices, and starts again with the first sixty', async () => {
    const onAddress = vi.fn()
    const list = useCatalogue({ shown: '180' }, onAddress)
    list.choose({ group: 'ingredients' })
    list.choose({ subcategory: 'hops' })
    await flushPromises()
    expect(browseCatalogue).toHaveBeenCalledTimes(1)
    expect(String(browseCatalogue.mock.calls[0]![0])).toBe('subcategory=hops&sort=shops&limit=60')
    expect(onAddress).toHaveBeenCalledWith({ group: 'ingredients', sub: 'hops' })
  })

  it('shows more until all are there, or the most the server gives', async () => {
    browseCatalogue.mockResolvedValue(answer(100, 60))
    const list = useCatalogue({}, vi.fn())
    await list.load()
    expect(list.moreToShow.value).toBe(40)
    browseCatalogue.mockResolvedValue(answer(100))
    list.showMore()
    await flushPromises()
    expect(String(browseCatalogue.mock.lastCall![0])).toBe('sort=shops&limit=120')
    expect(list.moreToShow.value).toBe(0)

    browseCatalogue.mockResolvedValue(answer(1000, 600))
    const most = useCatalogue({ shown: '600' }, vi.fn())
    await most.load()
    expect(most.moreToShow.value).toBe(0)
  })

  it('drops an answer that comes after a later question', async () => {
    let late!: (value: unknown) => void
    browseCatalogue.mockReturnValueOnce(new Promise((resolve) => { late = resolve }))
    const list = useCatalogue({}, vi.fn())
    const first = list.load()
    browseCatalogue.mockResolvedValueOnce(answer(1))
    await list.load()
    late(answer(9))
    await first
    expect(list.answer.value?.total).toBe(1)
    expect(list.loading.value).toBe(false)
  })

  it('waits for a pause in the typing', async () => {
    vi.useFakeTimers()
    const list = useCatalogue({}, vi.fn())
    list.typing.value = 'ci'
    await vi.advanceTimersByTimeAsync(200)
    list.typing.value = 'citra '
    await vi.advanceTimersByTimeAsync(299)
    expect(browseCatalogue).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(browseCatalogue).toHaveBeenCalledTimes(1)
    expect(String(browseCatalogue.mock.calls[0]![0])).toContain('q=citra&')
    vi.useRealTimers()
  })

  it('has the last list at once on the way back, but not another one', async () => {
    await useCatalogue({ q: 'citra' }, vi.fn()).load()
    expect(useCatalogue({ q: 'citra' }, vi.fn()).answer.value?.total).toBe(3)
    expect(useCatalogue({ q: 'saaz' }, vi.fn()).answer.value).toBeNull()
  })

  it('follows the address, and clears everything but the order', async () => {
    const onAddress = vi.fn()
    const list = useCatalogue({}, onAddress)
    list.follow({ q: 'saaz', sort: 'name' })
    await flushPromises()
    expect(list.typing.value).toBe('saaz')
    expect(list.narrowed.value).toBe(true)
    list.follow({ q: 'saaz', sort: 'name' })
    await flushPromises()
    expect(browseCatalogue).toHaveBeenCalledTimes(1)
    list.clear()
    await flushPromises()
    expect(list.typing.value).toBe('')
    expect(list.narrowed.value).toBe(false)
    expect(onAddress).toHaveBeenLastCalledWith({ sort: 'name' })
  })

  it('says why the list could not be read', async () => {
    browseCatalogue.mockRejectedValue(new Error('No connection'))
    const list = useCatalogue({}, vi.fn())
    await list.load()
    expect(list.error.value).toBe('No connection')
    expect(list.loading.value).toBe(false)
  })
})
