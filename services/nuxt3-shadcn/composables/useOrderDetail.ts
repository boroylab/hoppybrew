/**
 * State and actions of the order page (pages/inventory/orders/[ref].vue): the
 * order's rows and attachments, Mark All as Shipped, Receive, the per-row
 * ship, revert, mark received and delete, Edit Order, and the attachment
 * upload and remove.
 *
 * The order is its reference and its supplier (#701): the address is
 * `/inventory/orders/{ref}?supplier={id|none}` (`orderPath`). An address with
 * no supplier, from before, opens the one order with that reference, or lists
 * the suppliers when more than one has it. Cancelled rows are shown and left
 * out of the totals; a cancelled order totals its own rows.
 *
 * Back and Forward between two addresses of the same reference -- two
 * suppliers' orders -- load the other order (#715.5): Nuxt keeps the page
 * when only the query changes, so the address is watched.
 *
 * Each row brings its linked product (#722.1) for the picture and Receive's
 * pack size; the page no longer loads the first 1000 products of the
 * catalogue for them.
 *
 * Everything lives on the page, so nothing is lost when a card or a dialog
 * unmounts. Extracted from the page (#66); the pure parts are in
 * orderDetail.ts. The ledger, the supplier lists and the upload limits are
 * reached through Nuxt's auto-imports, as the page did.
 */
import { computed, onMounted, ref, watch } from 'vue'
import type { WantedItem, WantedItemUpdateInput, MarkAsShippedInput, ReceiveOrderInput } from '~/composables/useInventoryLedger'
import {
    ORDER_PREV_STATUS,
    countedOrderRows,
    isNonStockLine,
    orderEdits,
    orderItemName,
    orderShipDialogText,
    orderStatusOf,
    withNote,
    type OrderAttachment,
    type OrderEditForm,
} from '~/composables/orderDetail'
import {
    inOrder,
    orderPath,
    orderSupplierKey,
    parseOrderSupplierQuery,
    rowSupplierKey,
    safeOrderReference,
    type OrderSupplierKey,
} from '~/composables/orderList'
import { emptyReceiveForm, linkedProductImageMap, receiveAllLine, receiveFormFor, type ReceiveAllLine } from '~/composables/shoppingList'
import { receiveBody } from '~/composables/receiveCost'
import { stillToCome } from '~/composables/receiveRest'
import { useOneAtATime } from '~/composables/useOneAtATime'
import { errorMessage } from '~/lib/errors'
import { plural } from '~/lib/plural'
import { orderCostTotals, type OrderCostRow } from '~/composables/orderTotals'
import { useCurrentUser } from '~/composables/useCurrentUser'
import { askFirst } from '@/lib/askFirst'
import { withoutAsking } from '@/lib/unsavedForms'
import { tx } from '@/lib/translate'

/** The reference in the address: the router decodes it; one more decode for an old double-encoded link. */
function orderRefFromParam(param: unknown): string {
    const raw = String(Array.isArray(param) ? param[0] : param ?? '')
    try {
        return decodeURIComponent(raw)
    } catch {
        return raw
    }
}

export function useOrderDetail() {
    const route = useRoute()
    const router = useRouter()
    // Refs, as Edit Order moves the page to another reference or supplier.
    const orderRef = ref(orderRefFromParam(route.params.ref))
    /** `undefined` until known: an address from before #701 has no supplier. */
    const supplierKey = ref<OrderSupplierKey | undefined>(parseOrderSupplierQuery(route.query?.supplier))

    type ToastApi = { success: (m: string) => void; error: (m: string) => void }
    const toast = useNuxtApp().$toast as ToastApi | undefined

    const inventoryLedger = useInventoryLedger()
    const { suppliers, fetchSuppliers } = useSupplierScraper()
    const { checkUploadSize } = useUploadLimits()
    const { buildUrl } = useApiConfig()

    /** A request of the order's own buttons is on its way (#281). */
    const { busy: saving, once } = useOneAtATime()

    const loading = ref(true)
    const error = ref<string | null>(null)
    const items = ref<WantedItem[]>([])
    const attachments = ref<OrderAttachment[]>([])
    const { readOnly } = useCurrentUser()

    onMounted(async () => {
        try {
            await Promise.all([fetchSuppliers(), loadData()])
        } catch (e) {
            error.value = errorMessage(e, tx('Failed to load order'))
        } finally {
            loading.value = false
        }
    })

    // Back or Forward to another order of the same page (#715.5): the
    // reference or the supplier in the address changed, and Nuxt kept the
    // page. Edit Order sets both before it replaces the address, so its own
    // move does not load twice.
    watch(
        () => [route.params?.ref, route.query?.supplier] as const,
        async ([refParam, supplierQuery]) => {
            // Leaving for another page: nothing to load here.
            if (refParam === undefined || refParam === '') return
            const nextRef = orderRefFromParam(refParam)
            const nextKey = parseOrderSupplierQuery(supplierQuery)
            if (nextRef === orderRef.value && nextKey === supplierKey.value) return
            orderRef.value = nextRef
            supplierKey.value = nextKey
            loading.value = true
            error.value = null
            try {
                await loadData()
            } catch (e) {
                error.value = errorMessage(e, tx('Failed to load order'))
            } finally {
                loading.value = false
            }
        },
    )

    /** The orders with this reference, when the address named no supplier and several have it. */
    const supplierChoices = ref<{ key: OrderSupplierKey; name: string; path: string }[]>([])

    const loadData = async () => {
        // Received rows too (#613), so the order shows everything it held,
        // and the cancelled ones (#701).
        const all = await inventoryLedger.fetchOrderItems({ cancelled: true })
        let sameRef = all.filter(i => i.order_reference === orderRef.value)
        supplierChoices.value = []
        // A link from before the supplier was deleted: its order has the name now (#344).
        const named = supplierKey.value
        const gone = sameRef.filter(i => i.gone_supplier_name)
        if (named !== undefined && gone.length && !sameRef.some(i => inOrder(i, orderRef.value, named))) {
            supplierKey.value = undefined
            sameRef = gone
        }
        if (supplierKey.value === undefined) {
            const keys = [...new Set(sameRef.map(rowSupplierKey))]
            if (keys.length === 1) supplierKey.value = keys[0]
            else {
                supplierChoices.value = keys.map((key) => {
                    const first = sameRef.find(i => rowSupplierKey(i) === key)
                    return {
                        key,
                        name: first?.supplier_name ?? tx('No supplier'),
                        path: orderPath(orderRef.value, key),
                    }
                })
            }
        }
        const key = supplierKey.value
        items.value = key === undefined ? [] : sameRef.filter(i => inOrder(i, orderRef.value, key))
        // The attachments are a brewer's (the server refuses a viewer even the
        // list): asking for them made the whole order fail to load.
        attachments.value = readOnly.value ? [] : await inventoryLedger.fetchOrderAttachments(orderRef.value)
    }

    /** The rows that count (`countedOrderRows`). */
    const countedItems = computed(() => countedOrderRows(items.value))

    // Derived order info
    const supplierName = computed(() => items.value[0]?.supplier_name ?? '–')
    const supplierId = computed(() => items.value[0]?.ordered_from_supplier_id)
    const orderedAt = computed(() => countedItems.value.map(i => i.ordered_at).filter(Boolean).sort()[0])
    const tracking = computed(() => countedItems.value.find(i => i.tracking_number)?.tracking_number)
    const expectedDelivery = computed(() => countedItems.value.find(i => i.expected_delivery)?.expected_delivery)
    // Each row at its own VAT rate and currency (#688); a row from before
    // is EUR at 20 %. Not the cancelled rows (#701).
    const costTotals = computed(() => orderCostTotals(countedItems.value as OrderCostRow[]))

    const orderStatus = computed(() => orderStatusOf(items.value))

    // From the rows' own linked products (#722.1), stored pictures first.
    const productImageById = computed(() => linkedProductImageMap(items.value, buildUrl))

    // ── Bulk Ship ────────────────────────────────────────────────────────────────
    const showShipDialog = ref(false)
    const shipForm = ref<MarkAsShippedInput>({ tracking_number: '', expected_delivery: '', notes: '' })
    const shippableItems = computed(() => items.value.filter(i => i.status === 'ordered'))

    const openShipDialog = () => {
        shipForm.value = {
            tracking_number: tracking.value ?? '',
            expected_delivery: expectedDelivery.value ?? '',
            notes: '',
        }
        showShipDialog.value = true
    }

    const handleBulkShip = once(async () => {
        // Counted before the reload, after which none of them is "ordered" (#600:
        // the toast said "0 items").
        const shipping = shippableItems.value
        try {
            await Promise.all(shipping.map(i => inventoryLedger.markAsShipped(i.id, shipForm.value)))
            showShipDialog.value = false
            await loadData()
            toast?.success(tx('{0} marked as shipped', [plural(shipping.length, 'item')]))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    })

    const shipDialogText = computed(() => orderShipDialogText(shippableItems.value.length))

    /** One row's truck button: shipped with no details, then the reload. */
    const shipOne = once(async (item: WantedItem) => {
        try {
            await inventoryLedger.markAsShipped(item.id, {})
            await loadData()
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    })

    // ── Per-item Receive ─────────────────────────────────────────────────────────
    const showReceiveDialog = ref(false)
    const selectedItem = ref<WantedItem | null>(null)
    const receiveForm = ref<ReceiveOrderInput>(emptyReceiveForm())

    // A row counted in packs is pre-filled as packs × pack size in its
    // product's unit (#595).
    const openReceiveDialog = (item: WantedItem) => {
        selectedItem.value = item
        receiveForm.value = receiveFormFor(item, item.linked_product ?? undefined)
        showReceiveDialog.value = true
    }

    const handleReceive = once(async () => {
        if (!selectedItem.value) return
        try {
            const answer = await inventoryLedger.receiveOrder(selectedItem.value.id, receiveBody(selectedItem.value, receiveForm.value))
            showReceiveDialog.value = false
            await loadData()
            toast?.success(stillToCome(answer.rest) ?? tx('Item received and inventory updated'))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    })

    // ── Receive all (#129) ───────────────────────────────────────────────────────
    const showReceiveAllDialog = ref(false)
    const receivingAll = ref(false)
    /** The lines as the dialog shows them, and as they are sent. */
    const receiveAllLines = ref<ReceiveAllLine[]>([])
    const receivableItems = computed(() => items.value.filter(i => i.status === 'ordered' || i.status === 'shipped'))

    const openReceiveAllDialog = () => {
        receiveAllLines.value = receivableItems.value.map(i => receiveAllLine(i, !isNonStockLine(i)))
        showReceiveAllDialog.value = true
    }

    // One line after the other: two of the same product would otherwise race
    // to make its stock item. A refused line stays open and the others go on.
    const handleReceiveAll = async () => {
        if (receivingAll.value) return
        receivingAll.value = true
        let received = 0
        const refused: string[] = []
        try {
            for (const line of receiveAllLines.value) {
                try {
                    if (line.form) await inventoryLedger.receiveOrder(line.id, line.form)
                    else await inventoryLedger.receiveWithoutStock(line.id)
                    received += 1
                } catch (e) {
                    refused.push(`${line.name}: ${errorMessage(e, tx('Failed'))}`)
                }
            }
            showReceiveAllDialog.value = false
            if (received) toast?.success(tx('{0} received', [plural(received, 'item')]))
            for (const reason of refused) toast?.error(reason)
            await loadData()
        } catch (e) {
            toast?.error(errorMessage(e, tx('Failed to load order')))
        } finally {
            receivingAll.value = false
        }
    }

    // ── A line that is not goods, and Delete (#701) ───────────────────────────────
    const markLineReceived = once(async (item: WantedItem) => {
        try {
            await inventoryLedger.receiveWithoutStock(item.id)
            await loadData()
            toast?.success(tx('{0} marked received', [orderItemName(item)]))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    })

    const deleteRow = async (item: WantedItem) => {
        const sure = await askFirst({
            title: tx('Delete {0} from this order?', [orderItemName(item)]),
            description: tx('It no longer counts in the totals. This cannot be undone.'),
            confirmLabel: tx('Delete this row'),
        })
        if (sure) await deleteRowNow(item)
    }
    const deleteRowNow = once(async (item: WantedItem) => {
        try {
            await inventoryLedger.deleteWantedItem(item.id)
            await loadData()
            toast?.success(tx('Row deleted'))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed to delete'))) }
    })

    // ── Revert status ─────────────────────────────────────────────────────────────
    const revertItem = once(async (item: WantedItem) => {
        const prev = ORDER_PREV_STATUS[item.status]
        if (!prev) return
        try {
            await inventoryLedger.updateWantedItem(item.id, { status: prev })
            await loadData()
            toast?.success(tx('Reverted to {0}', [prev]))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed to revert'))) }
    })

    // ── Correct price, of a line that has been received ───────────────────────────
    const showPriceDialog = ref(false)
    const pricedItem = ref<WantedItem | null>(null)
    const openPriceDialog = (item: WantedItem) => {
        pricedItem.value = item
        showPriceDialog.value = true
    }
    const handleCorrectPrice = once(async (price: number) => {
        if (!pricedItem.value) return
        try {
            await inventoryLedger.updateWantedItem(pricedItem.value.id, { order_cost_gross: price })
            showPriceDialog.value = false
            await loadData()
            toast?.success(tx('Price corrected'))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    })

    // ── Edit Order ────────────────────────────────────────────────────────────────
    const showEditDialog = ref(false)
    // No supplier is null, so the Select shows "Select supplier" (#595: 0 left
    // it blank).
    const editForm = ref<OrderEditForm>({
        order_reference: '',
        supplier_id: null,
        tracking_number: '',
        expected_delivery: '',
        notes: '',
    })
    /** The form as it was opened, to know what was changed. */
    let openedForm = editForm.value

    const openEditDialog = () => {
        editForm.value = {
            order_reference: orderRef.value,
            supplier_id: supplierId.value ?? null,
            tracking_number: tracking.value ?? '',
            expected_delivery: expectedDelivery.value ?? '',
            notes: '',
        }
        openedForm = { ...editForm.value }
        showEditDialog.value = true
    }

    /** Point the page at another order, and the address with it. */
    const moveTo = (nextRef: string, nextSupplier: OrderSupplierKey | undefined) => {
        if (nextRef === orderRef.value && nextSupplier === supplierKey.value) return
        orderRef.value = nextRef
        supplierKey.value = nextSupplier
        withoutAsking(() => router.replace(orderPath(nextRef, nextSupplier)))
    }

    /**
     * Whether to save, asked when the shop has an order with that number: an
     * order is its number and its shop (#701), so the two become one for good.
     */
    const sureToJoin = async (reference: string, key: OrderSupplierKey | undefined): Promise<boolean> => {
        if (key === undefined || (reference === orderRef.value && key === supplierKey.value)) return true
        const there = (await inventoryLedger.fetchOrderItems({ cancelled: true })).filter(i => inOrder(i, reference, key))
        if (!there.length) return true
        return askFirst({
            title: tx('Put the two orders together?'),
            description: tx('You already have an order {0} ({1}). The two become one order, and it cannot be split again.', [reference, plural(there.length, 'item')]),
            confirmLabel: tx('Put them together'),
            cancelLabel: tx('Keep them apart'),
            destructive: false,
        })
    }

    const handleEditOrder = once(async () => {
        // Only what was changed is sent, so lines that differ stay as they
        // are, and an emptied box empties the field (#267).
        const updates = orderEdits(openedForm, editForm.value)
        const note = editForm.value.notes.trim()
        const moves = updates.ordered_from_supplier_id !== undefined
        const newKey = moves ? orderSupplierKey(editForm.value.supplier_id || null) : supplierKey.value
        try {
            const reference = editForm.value.order_reference
            const stored = reference === orderRef.value ? reference : safeOrderReference(reference).trim()
            // An order is found by its number: it was "Order updated", with the old one kept.
            if (!stored) {
                toast?.error(tx('The new order reference is empty'))
                return
            }
            if (!(await sureToJoin(stored, newKey))) return
        } catch (e) {
            toast?.error(errorMessage(e, tx('Failed to update order')))
            return
        }
        // A new reference first, as one request that takes the order's rows
        // and its attachments along (#715.2): saving it row by row left the
        // files under the old reference. '/', '\\', '?', '#' and '%' become
        // '-', as the API stores them (#699).
        const typed = editForm.value.order_reference
        let keptFiles = ''
        if (typed !== orderRef.value && supplierKey.value !== undefined) {
            try {
                const key = supplierKey.value
                const gone = items.value[0]?.gone_supplier_name
                const renamed = await inventoryLedger.renameOrder(
                    orderRef.value,
                    typeof key === 'number' ? key : null,
                    typed,
                    ...(gone ? [gone] : []),
                )
                if (renamed.attachments_kept) {
                    keptFiles = orderRef.value
                }
                moveTo(renamed.order_reference, supplierKey.value)
            } catch (e) {
                toast?.error(errorMessage(e, tx('Failed to update order')))
                return
            }
        }
        try {
            await Promise.all(items.value.map((item) => {
                const body: WantedItemUpdateInput = note ? { ...updates, notes: withNote(item.notes, note) } : updates
                return Object.keys(body).length ? inventoryLedger.updateWantedItem(item.id, body) : null
            }))
            showEditDialog.value = false
            // Another supplier, or none any more, is another order (#701): its address.
            moveTo(orderRef.value, newKey)
            await loadData()
            toast?.success(keptFiles
                ? tx("Order updated. Its files stay under {0}: another supplier's order has that reference too.", [keptFiles])
                : tx('Order updated'))
        } catch (e) {
            toast?.error(errorMessage(e, tx('Failed to update order')))
            // The rename went through: show the order as it now is.
            await loadData().catch(() => {})
        }
    })

    // ── Attachments ───────────────────────────────────────────────────────────────
    const uploading = ref(false)

    // The files picked in the card's file box or dropped on it (#719.2), one
    // after the other. The card empties its file box after every pick, so
    // the same file can be picked again.
    const handleFileUpload = async (files: File[]) => {
        if (!files.length || uploading.value) return
        uploading.value = true
        let attached = 0
        try {
            for (const file of files) {
                try {
                    // Past the server's cap the upload would only come back as a 413 (#554).
                    const refusal = await checkUploadSize(file, 'attachment')
                    if (refusal) {
                        toast?.error(refusal)
                        continue
                    }
                    await inventoryLedger.uploadOrderAttachment(orderRef.value, file)
                    attached += 1
                    toast?.success(tx('{0} attached', [file.name]))
                } catch (e) {
                    toast?.error(errorMessage(e, tx('Upload failed')))
                }
            }
            if (attached) await loadData()
        } catch (e) {
            toast?.error(errorMessage(e, tx('Failed to load order')))
        } finally {
            uploading.value = false
        }
    }

    const handleDeleteAttachment = async (attachment: OrderAttachment) => {
        const sure = await askFirst({
            title: tx('Delete {0}?', [attachment.filename]),
            description: tx('The file is deleted from HoppyBrew. This cannot be undone.'),
            confirmLabel: tx('Delete file'),
        })
        if (!sure) return
        try {
            await inventoryLedger.deleteOrderAttachment(orderRef.value, attachment.id)
            await loadData()
            toast?.success(tx('Attachment removed'))
        } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
    }

    return {
        router,
        orderRef,
        supplierKey,
        supplierChoices,
        suppliers,
        loading,
        saving,
        error,
        items,
        countedItems,
        attachments,
        loadData,
        supplierName,
        supplierId,
        orderedAt,
        tracking,
        expectedDelivery,
        costTotals,
        orderStatus,
        productImageById,
        showShipDialog,
        shipForm,
        shippableItems,
        openShipDialog,
        handleBulkShip,
        shipDialogText,
        shipOne,
        showReceiveDialog,
        selectedItem,
        receiveForm,
        openReceiveDialog,
        handleReceive,
        showPriceDialog,
        pricedItem,
        openPriceDialog,
        handleCorrectPrice,
        showReceiveAllDialog,
        receivingAll,
        receiveAllLines,
        receivableItems,
        openReceiveAllDialog,
        handleReceiveAll,
        revertItem,
        markLineReceived,
        deleteRow,
        showEditDialog,
        editForm,
        openEditDialog,
        handleEditOrder,
        uploading,
        handleFileUpload,
        handleDeleteAttachment,
    }
}
