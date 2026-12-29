/**
 * The Products page's list (#416): what narrows it, the server's answer, and
 * the page's address, which keeps the choices so that a link and the Back
 * button return to the same list.
 *
 * Browsing and searching are one thing: words, a category, a shop or a tag
 * only narrow the list, and the server gives the same cards either way. It
 * shows sixty products, and "Show more" adds the next ones under them.
 */
import { computed, ref, watch } from 'vue'
import { useSupplierProducts, type CatalogueAnswer } from '@/composables/useSupplierProducts'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

/** How many products the list starts with, and how many "Show more" adds. */
export const CATALOGUE_STEP = 60
/** The most the server gives in one answer. */
export const CATALOGUE_MOST = 600

export const CATALOGUE_SORTS = ['shops', 'price', 'name'] as const
export type CatalogueSort = (typeof CATALOGUE_SORTS)[number]

/** What narrows the list. An empty value narrows nothing. */
export interface CatalogueChoices {
  typed: string
  /** A shop's number. */
  shop: string
  group: string
  subcategory: string
  tags: string[]
  priced: boolean
  inStock: boolean
  /** What no shop sells any more, instead of what they do. */
  gone: boolean
  sort: CatalogueSort
}

const NOTHING_CHOSEN: CatalogueChoices = {
  typed: '', shop: '', group: '', subcategory: '', tags: [], priced: false, inStock: false, gone: false, sort: 'shops',
}

const first = (value: unknown): string => {
  const one = Array.isArray(value) ? value[0] : value
  return typeof one === 'string' ? one.trim() : ''
}

/** The choices as the API takes them; no page and no order. */
export function catalogueParams(choices: CatalogueChoices): URLSearchParams {
  const params = new URLSearchParams()
  if (choices.typed.trim()) params.set('q', choices.typed.trim())
  if (choices.shop) params.set('supplier_id', choices.shop)
  if (choices.subcategory) params.set('subcategory', choices.subcategory)
  else if (choices.group) params.set('group', choices.group)
  for (const tag of choices.tags) params.append('tag', tag)
  if (choices.priced) params.set('priced', 'true')
  if (choices.inStock) params.set('in_stock', 'true')
  if (choices.gone) params.set('gone', 'true')
  return params
}

/** The page's address for the choices, with only what is not as usual. */
export function catalogueRoute(choices: CatalogueChoices, shown = CATALOGUE_STEP): Record<string, string> {
  const query: Record<string, string> = {}
  if (choices.typed.trim()) query.q = choices.typed.trim()
  if (choices.shop) query.supplier = choices.shop
  if (choices.group) query.group = choices.group
  if (choices.subcategory) query.sub = choices.subcategory
  if (choices.tags.length) query.tags = choices.tags.join(',')
  if (choices.priced) query.priced = '1'
  if (choices.inStock) query.stock = '1'
  if (choices.gone) query.gone = '1'
  if (choices.sort !== 'shops') query.sort = choices.sort
  if (shown > CATALOGUE_STEP) query.shown = String(shown)
  return query
}

/**
 * The choices in an address. The links of earlier versions still work:
 * `search` and `availability`; what they have that is gone is left out.
 */
export function choicesFromRoute(query: Record<string, unknown>): { choices: CatalogueChoices; shown: number } {
  const shop = parseInt(first(query.supplier))
  const sort = first(query.sort) as CatalogueSort
  const shown = parseInt(first(query.shown))
  const availability = first(query.availability)
  return {
    choices: {
      typed: first(query.q) || first(query.search),
      shop: Number.isFinite(shop) ? String(shop) : '',
      group: first(query.group),
      subcategory: first(query.sub),
      tags: [...new Set(first(query.tags).split(',').map((tag) => tag.trim()).filter(Boolean))],
      priced: first(query.priced) === '1',
      inStock: first(query.stock) === '1' || availability === 'in_stock',
      gone: first(query.gone) === '1' || availability === 'gone',
      sort: CATALOGUE_SORTS.includes(sort) ? sort : 'shops',
    },
    shown: Number.isFinite(shown) ? Math.min(Math.max(shown, CATALOGUE_STEP), CATALOGUE_MOST) : CATALOGUE_STEP,
  }
}

// The last list, for the way back from a product: it is there at once, at the
// place it was left, while the server is asked again.
let last: { address: string; answer: CatalogueAnswer } | null = null
/** For the tests: as after a reload of the page. */
export const forgetCatalogue = () => { last = null }

export function useCatalogue(query: Record<string, unknown>, onAddress: (query: Record<string, string>) => unknown) {
  const { browseCatalogue } = useSupplierProducts()

  const start = choicesFromRoute(query)
  const choices = ref<CatalogueChoices>(start.choices)
  const shown = ref(start.shown)
  const address = () => JSON.stringify(catalogueRoute(choices.value, shown.value))

  const answer = ref<CatalogueAnswer | null>(last?.address === address() ? last.answer : null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  // Answers that arrive out of order are dropped.
  let latest = 0
  async function load() {
    const request = ++latest
    const asked = address()
    loading.value = true
    error.value = null
    try {
      const params = catalogueParams(choices.value)
      params.set('sort', choices.value.sort)
      params.set('limit', String(shown.value))
      const found = await browseCatalogue(params)
      if (request !== latest) return
      answer.value = found
      last = { address: asked, answer: found }
    } catch (e) {
      if (request !== latest) return
      error.value = errorMessage(e, tx('Failed to load products'))
    } finally {
      if (request === latest) loading.value = false
    }
  }

  // Several choices can change in one go: one address, one question.
  let queued = false
  const changed = () => {
    if (queued) return
    queued = true
    queueMicrotask(() => {
      queued = false
      onAddress(catalogueRoute(choices.value, shown.value))
      load()
    })
  }

  /** Other choices start again with the first sixty. */
  function choose(some: Partial<CatalogueChoices>) {
    choices.value = { ...choices.value, ...some }
    shown.value = CATALOGUE_STEP
    changed()
  }

  const showMore = () => {
    shown.value = Math.min(shown.value + CATALOGUE_STEP, CATALOGUE_MOST)
    changed()
  }
  const moreToShow = computed(() =>
    shown.value >= CATALOGUE_MOST ? 0 : Math.max(0, (answer.value?.total ?? 0) - (answer.value?.products.length ?? 0)))

  // Typing waits for a pause, so a phone does not ask for every letter.
  const typing = ref(choices.value.typed)
  let timer: ReturnType<typeof setTimeout> | undefined
  watch(typing, (text) => {
    clearTimeout(timer)
    if (text.trim() !== choices.value.typed) timer = setTimeout(() => choose({ typed: text.trim() }), 300)
  })
  const stop = () => clearTimeout(timer)

  function clear() {
    stop()
    typing.value = ''
    choose({ ...NOTHING_CHOSEN, sort: choices.value.sort })
  }
  const narrowed = computed(() => catalogueParams(choices.value).size > 0)

  /** The address changed under the page: the menu, or a link to it. */
  function follow(query: Record<string, unknown>) {
    const next = choicesFromRoute(query)
    if (JSON.stringify(catalogueRoute(next.choices, next.shown)) === address()) return
    stop()
    choices.value = next.choices
    shown.value = next.shown
    typing.value = next.choices.typed
    load()
  }

  return { follow, choices, typing, answer, loading, error, load, choose, clear, narrowed, showMore, moreToShow, stop }
}
