/**
 * The stock count's items, the count being typed, its draft in localStorage,
 * and the filtered rows (#66).
 *
 * Extracted from pages/inventory/count.vue with the requests and the draft
 * handling unchanged:
 *
 *   - The whole active list is read in pages of 500.
 *   - The count is written to localStorage after every change, but only once
 *     the brewer has said what to do with a draft found on arrival.
 *   - With "only uncounted" on, a row counted just now stays put until the
 *     filters change.
 *
 * The rules are in `stockCount.ts`; the steps after counting are
 * `useStockCountSteps`.
 */
import { computed, ref, watch } from 'vue'
import type { StockItem, useInventoryLedger } from '~/composables/useInventoryLedger'
import {
  buildStockCountRows,
  changedStockCountRows,
  clearStockCountDraft,
  filterStockCountRows,
  groupStockCountRows,
  loadStockCountDraft,
  movedStockCountRows,
  reconcileStockCountEntries,
  sameAsAppInput,
  saveStockCountDraft,
  stockCountCategoryOptions,
  stockCountProgress,
  stockCountProgressLabel,
  type StockCountDraft,
  type StockCountEntries,
  type StockCountRow,
  type StockCountSeen,
} from '@/composables/stockCount'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { allStockItems } from '@/composables/inventoryLedger/allStockItems'
import { errorMessage } from '@/lib/errors'
import { journalOwner } from '@/lib/journal/waiting'
import { tx } from '@/lib/translate'

/**
 * This device's storage for the draft of `owner`: whoever signs in next on the
 * same phone has a count of their own. A draft from before that has no name,
 * and belongs to who opens the page first.
 */
const draftStorage = (owner: number | null): Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> | null => {
  let storage: Storage
  try {
    storage = window.localStorage
  } catch {
    return null
  }
  if (!storage || owner === null) return storage
  const own = (key: string) => `${key}.${owner}`
  return {
    getItem: (key) => storage.getItem(own(key)) ?? storage.getItem(key),
    setItem: (key, value) => {
      storage.setItem(own(key), value)
      storage.removeItem(key)
    },
    removeItem: (key) => {
      storage.removeItem(own(key))
      storage.removeItem(key)
    },
  }
}

export function useStockCount(ledger: ReturnType<typeof useInventoryLedger>) {
  // -------------------------------------------------------------------------
  // Items
  // -------------------------------------------------------------------------

  const items = ref<StockItem[]>([])
  const loading = ref(true)
  const loadError = ref<string | null>(null)

  const fetchAllItems = () => allStockItems(ledger.fetchStockItems, { active_only: true })

  // -------------------------------------------------------------------------
  // The count and its draft
  // -------------------------------------------------------------------------

  const entries = ref<StockCountEntries>({})
  // What the app said of each item when it was counted (`movedRows`).
  const seen = ref<StockCountSeen>({})
  const startedAt = ref<string | undefined>(undefined)
  const note = ref('')

  // A draft found on arrival waits here until the brewer says what to do with
  // it. Nothing is written to storage while it waits: an empty count would
  // otherwise overwrite the very draft being offered.
  const { user } = useCurrentUser()
  let owner: number | null = null
  const browserStorage = () => draftStorage(owner)
  const pendingDraft = ref<StockCountDraft | null>(null)
  const draftDecided = ref(false)
  const droppedFromDraft = ref(0)
  const draftStored = ref(true)

  const hasEntries = computed(() => Object.keys(entries.value).length > 0)

  watch(
    [entries, seen, note],
    () => {
      if (!draftDecided.value) return
      if (hasEntries.value && !startedAt.value) startedAt.value = new Date().toISOString()
      if (!hasEntries.value) startedAt.value = undefined
      draftStored.value = saveStockCountDraft(browserStorage(), {
        entries: entries.value,
        seen: seen.value,
        startedAt: startedAt.value,
        note: note.value,
      })
    },
    { deep: true }
  )

  const pendingDraftCount = computed(() => Object.keys(pendingDraft.value?.entries ?? {}).length)

  const continueDraft = () => {
    const draft = pendingDraft.value
    if (!draft) return
    const reconciled = reconcileStockCountEntries(draft.entries, items.value)
    droppedFromDraft.value = reconciled.dropped
    startedAt.value = draft.startedAt
    note.value = draft.note ?? ''
    pendingDraft.value = null
    draftDecided.value = true
    seen.value = draft.seen ?? {}
    entries.value = reconciled.entries
  }

  const discardDraft = () => {
    clearStockCountDraft(browserStorage())
    pendingDraft.value = null
    draftDecided.value = true
  }

  /** Empty the count (the draft follows through the watch above). */
  const clearCount = () => {
    entries.value = {}
    seen.value = {}
    note.value = ''
    droppedFromDraft.value = 0
  }

  /** The count is in the ledger now; the draft has done its job. */
  const forgetSavedCount = () => {
    clearCount()
    clearStockCountDraft(browserStorage())
  }

  // -------------------------------------------------------------------------
  // Rows, filters, progress
  // -------------------------------------------------------------------------

  const search = ref('')
  const category = ref('all')
  const onlyUncounted = ref(false)
  // With "only uncounted" on, a row counted just now stays where it is until
  // the filter is changed. Otherwise it would vanish at the first digit, and the
  // list would jump up under the thumb at every "None left".
  const lingering = ref<number[]>([])

  const rows = computed(() => buildStockCountRows(items.value, entries.value))
  const progress = computed(() => stockCountProgress(rows.value))
  const progressLabel = computed(() => stockCountProgressLabel(progress.value))
  const progressPercent = computed(() => (progress.value.total ? Math.round((progress.value.counted / progress.value.total) * 100) : 0))
  const categoryOptions = computed(() => stockCountCategoryOptions(rows.value))
  const visibleRows = computed(() =>
    filterStockCountRows(rows.value, {
      search: search.value,
      category: category.value,
      onlyUncounted: onlyUncounted.value,
      keepIds: lingering.value,
    })
  )
  const groups = computed(() => groupStockCountRows(visibleRows.value))
  const changedRows = computed(() => changedStockCountRows(rows.value))
  /** Counted before a brew or a purchase changed the stock; to be counted again. */
  const movedRows = computed(() => movedStockCountRows(rows.value, seen.value))
  const firstInvalid = computed(() => rows.value.find((row) => row.status === 'invalid') ?? null)

  watch([search, category, onlyUncounted], () => {
    lingering.value = []
  })

  const resetFilters = () => {
    search.value = ''
    category.value = 'all'
    onlyUncounted.value = false
  }

  const setCount = (id: number, text: string) => {
    const next = { ...entries.value }
    if (text.trim() === '') delete next[String(id)]
    else next[String(id)] = text
    entries.value = next
    const held = rows.value.find((row) => row.id === id)?.onHand
    if (held !== undefined) seen.value = { ...seen.value, [String(id)]: held }
    if (onlyUncounted.value && !lingering.value.includes(id)) lingering.value = [...lingering.value, id]
  }

  const noneLeft = (row: StockCountRow) => setCount(row.id, '0')
  const sameAsApp = (row: StockCountRow) => {
    const text = sameAsAppInput(row.onHand)
    if (text !== null) setCount(row.id, text)
  }
  const countMovedAgain = () => {
    const again = new Set(movedRows.value.map((row) => String(row.id)))
    entries.value = Object.fromEntries(Object.entries(entries.value).filter(([id]) => !again.has(id)))
  }
  /** Counted after the change, or looked at once more: the counts stand. */
  const keepMovedCounts = () => {
    seen.value = { ...seen.value, ...Object.fromEntries(movedRows.value.map((row) => [String(row.id), row.now])) }
  }
  const clearRow = (row: StockCountRow) => setCount(row.id, '')

  // -------------------------------------------------------------------------
  // Loading
  // -------------------------------------------------------------------------

  /** Reload the list, keeping what was typed for the items that still exist. */
  const refreshItems = async () => {
    try {
      items.value = await fetchAllItems()
      const reconciled = reconcileStockCountEntries(entries.value, items.value)
      if (reconciled.dropped > 0) {
        droppedFromDraft.value += reconciled.dropped
        entries.value = reconciled.entries
      }
      loadError.value = null
    } catch (e) {
      loadError.value = errorMessage(e, tx('Failed to load the stock list'))
    }
  }

  /** On arrival: the list, then whether a draft is waiting. */
  const start = async () => {
    try {
      items.value = await fetchAllItems()
    } catch (e) {
      loadError.value = errorMessage(e, tx('Failed to load the stock list'))
    } finally {
      loading.value = false
    }
    owner = user.value?.id ?? journalOwner()
    const draft = loadStockCountDraft(browserStorage())
    if (draft) pendingDraft.value = draft
    else draftDecided.value = true
  }

  return {
    items,
    loading,
    loadError,
    entries,
    seen,
    startedAt,
    note,
    pendingDraft,
    droppedFromDraft,
    draftStored,
    hasEntries,
    pendingDraftCount,
    continueDraft,
    discardDraft,
    clearCount,
    forgetSavedCount,
    search,
    category,
    onlyUncounted,
    rows,
    progress,
    progressLabel,
    progressPercent,
    categoryOptions,
    visibleRows,
    groups,
    changedRows,
    movedRows,
    countMovedAgain,
    keepMovedCounts,
    firstInvalid,
    resetFilters,
    setCount,
    noneLeft,
    sameAsApp,
    clearRow,
    refreshItems,
    start,
  }
}

export type StockCountState = ReturnType<typeof useStockCount>
