<script setup lang="ts">
import { nextTick } from 'vue'
import type { WantedItem, WantedItemPriority, MarkAsOrderedInput, MarkAsShippedInput, ReceiveOrderInput } from '~/composables/useInventoryLedger'
import { emptyReceiveForm, productPackLabel, receiveFormFor, shoppingListUnitChoices, wantedItemName, wantedReason, wantedRowDeletable, wantedStatusTimeline } from '~/composables/shoppingList'
import type { WantedTimelineState } from '~/composables/shoppingList'
import ReceiveCostNote from '~/components/inventory/ReceiveCostNote.vue'
import { receiveBody } from '~/composables/receiveCost'
import ReceiveRestQuestion from '~/components/inventory/ReceiveRestQuestion.vue'
import { restUnanswered, stillToCome } from '~/composables/receiveRest'
import OrderPriceDialog from '~/components/inventory/order/OrderPriceDialog.vue'
import { isNonStockLine } from '~/composables/orderDetail'
import { formatMoney, rowPriceWithVat } from '~/composables/orderTotals'
import { productImageSrc } from '~/composables/productImage'
import { useTypedForm } from '~/composables/useTypedForm'
import { useOneAtATime } from '~/composables/useOneAtATime'
import { errorMessage } from '~/lib/errors'
import { withIds } from '~/lib/withIds'
import { formatDate as formatAppDate } from '~/lib/dates'
import { shownMoney } from '@/lib/numbers'
import { askFirst } from '@/lib/askFirst'
import { askBeforeLeaving, withoutAsking } from '@/lib/unsavedForms'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

const route = useRoute()
const router = useRouter()
const itemId = parseInt(route.params.id as string)
type ToastApi = { success: (m: string) => void; error: (m: string) => void }
const toast = useNuxtApp().$toast as ToastApi | undefined

const inventoryLedger = useInventoryLedger()
const { suppliers, fetchSuppliers } = useSupplierScraper()
const { buildUrl } = useApiConfig()
const { user, load: loadUser } = useCurrentUser()

// A viewer reads the item and the API refuses every change (#589), as on the
// list (#581): no Delete, no workflow steps, the details as text, and a note
// saying so. The suppliers only feed Mark as Ordered, and a viewer may not
// read them, so a viewer does not ask.
const readOnly = computed(() => user.value?.role === 'viewer')

const item = ref<WantedItem | null>(null)
const loading = ref(true)
const { busy: saving, once } = useOneAtATime()
const error = ref<string | null>(null)

// The row is asked for by id (#607). It used to be picked out of the list,
// which holds only the active rows, so a row that had just been received --
// or a received or cancelled one opened from the list's status filter -- was
// "not found".
const loadItem = async () => {
    loading.value = true
    error.value = null
    try {
        if (!Number.isInteger(itemId)) throw Object.assign(new Error(tx('Item not found')), { status: 404 })
        item.value = await inventoryLedger.fetchWantedItem(itemId)
    } catch (e) {
        item.value = null
        const missing = typeof e === 'object' && e !== null && 'status' in e && e.status === 404
        error.value = missing ? tx('Item not found') : errorMessage(e, tx('Failed to load item'))
    } finally {
        loading.value = false
    }
}

// After a step the page shows the step's answer: since #613 each one answers
// with the row as `fetchWantedItem` gives it, linked names and all (Receive
// in its `item`). #607 read the row again after every step, because the
// answers had no names and a product row lost its title.

// Received and cancelled are where a row ends: no step is left, and a
// received row's purchase is already on the stock ledger. Such a row is
// shown, with its details as text.
const closed = computed(() => item.value?.status === 'received' || item.value?.status === 'cancelled')
const detailsAsText = computed(() => readOnly.value || closed.value)

// Receive is offered from wanted and ordered too, as the API and the list
// allow (#613): what came in without being marked ordered or shipped. Before
// it is shipped the form waits behind "Receive now", so a wanted row does
// not open with two forms; a shipped row shows it straight away.
const canReceive = computed(() =>
    !readOnly.value && ['wanted', 'ordered', 'shipped'].includes(item.value?.status ?? ''))
const receiveOpen = ref(false)
const showReceiveForm = computed(() => item.value?.status === 'shipped' || receiveOpen.value)

// A shipping, fee, discount or refund line is not goods (#701.2): it is
// marked received with no stock item, as on the order page (#715.3). Receive
// used to make an "other" stock item of it.
const nonStockLine = computed(() => !!item.value && isNonStockLine(item.value))

// A row received into stock cannot be deleted (#613): it is the record of its
// purchase, which is on the stock ledger. A received row with nothing on the
// ledger -- an imported order's, a line received without stock -- can be, as
// on the order page (#701.3, #715.3).
const canDelete = computed(() => !readOnly.value && !!item.value && wantedRowDeletable(item.value))
const onStockLedger = computed(() => item.value?.status === 'received' && !wantedRowDeletable(item.value))

onMounted(async () => {
    // Who is signed in first (cached after the sidebar's call).
    await loadUser()
    await Promise.all([
        loadItem(),
        readOnly.value ? Promise.resolve([]) : fetchSuppliers(),
    ])
})

// --- linked product ---
// It comes with the row (#722.1); it was looked up in the first 1000
// products of the catalogue, and most of a full scrape was not there.
const linkedProduct = computed(() => item.value?.linked_product ?? null)
const linkedProductImage = computed(() => (linkedProduct.value ? productImageSrc(linkedProduct.value, buildUrl) : null))
// In the product's own currency (#719.3): 3,490 HUF read "3.490,00 €".
const linkedProductPrice = computed(() =>
    linkedProduct.value ? formatMoney(linkedProduct.value.price, (linkedProduct.value.currency || 'EUR').toUpperCase()) : '')
// Beside a price in another currency, what the estimate counts it as.
const linkedProductPriceEur = computed(() => {
    const p = linkedProduct.value
    return p?.price_eur && (p.currency || 'EUR').toUpperCase() !== 'EUR' ? tx('about {0}', [formatMoney(p.price_eur)]) : ''
})

// --- editable fields ---
// A step shows the row the server answers with, but only its own form is done:
// what is typed in the others stays (#401).
const details = useTypedForm({
    quantity: 0,
    unit: '',
    priority: 'normal' as WantedItemPriority,
    reason: '',
    notes: '',
    price_notes: '',
    estimated_cost: null as number | null,
    order_cost_gross: null as number | null,
})
const editForm = details.form

watch(item, (val) => {
    if (!val) return
    details.fill({
        quantity: val.quantity,
        unit: val.unit || '',
        priority: val.priority,
        reason: val.reason || '',
        notes: val.notes || '',
        price_notes: val.price_notes || '',
        estimated_cost: val.estimated_cost ?? null,
        order_cost_gross: rowPriceWithVat(val),
    })
}, { immediate: true })

const putDetails = async () => {
    if (!item.value) return
    // As typed: `updateWantedItem` sends an emptied field as null, which
    // clears it (#538). `|| undefined` left it out, so a cleared reason or
    // note came back on reload, and a cleared cost was sent as '' and
    // refused.
    // A new quantity or unit has its estimate worked out again by the API
    // (#613), unless the estimate was changed here too; the answer shows it.
    // Only what was typed: the page may have stood open while the amount was
    // changed on the list. An item still wanted has no order cost: Mark as
    // Ordered asks for it.
    const { price_notes: _, order_cost_gross, ...typed } = details.typed()
    const saved = await inventoryLedger.updateWantedItem(item.value.id, {
        ...typed,
        ...(item.value.status === 'wanted' || order_cost_gross === undefined ? {} : { order_cost_gross }),
    })
    details.saved()
    item.value = saved
    await nextTick()
}

/** Details that were typed and not saved go with the step (#401). */
const putTypedDetails = async () => {
    if (details.isTyped()) await putDetails()
}

const saveDetails = once(async () => {
    try {
        await putDetails()
        toast?.success(tx('Saved'))
    } catch (e) {
        toast?.error(errorMessage(e, tx('Failed to save')))
    }
})

// --- workflow forms ---
// No supplier is null, so the Select shows "Select supplier" (#595: 0 left
// it blank).
const order = useTypedForm<MarkAsOrderedInput>({ supplier_id: null, order_reference: '', order_cost_gross: undefined, notes: '' })
const shipping = useTypedForm<MarkAsShippedInput>({ tracking_number: '', expected_delivery: '', notes: '' })
const receiving = useTypedForm<ReceiveOrderInput>(emptyReceiveForm())
const orderForm = order.form
const shipForm = shipping.form
const receiveForm = receiving.form

// The suppliers the Select can offer: a row with no id has nothing to pick it by.
const supplierOptions = computed(() => withIds(suppliers.value))

watch(item, (val) => {
    if (!val) return
    order.fill({
        supplier_id: val.ordered_from_supplier_id || null,
        order_reference: val.order_reference || '',
        order_cost_gross: rowPriceWithVat(val) ?? undefined,
        notes: '',
    })
    shipping.fill({
        tracking_number: val.tracking_number || '',
        expected_delivery: val.expected_delivery || '',
        notes: '',
    })
}, { immediate: true })

// Receiving a row counted in packs pre-fills packs × pack size in the
// product's unit (#595), so it waits for the product as well as the row.
watch([item, linkedProduct], ([val, product]) => {
    if (val) receiving.fill(receiveFormFor(val, product))
}, { immediate: true })

// Of the forms on screen (#253).
askBeforeLeaving(() =>
    (!detailsAsText.value && details.isTyped()) ||
    (!readOnly.value && item.value?.status === 'wanted' && order.isTyped()) ||
    (!readOnly.value && item.value?.status === 'ordered' && shipping.isTyped()) ||
    (canReceive.value && showReceiveForm.value && !nonStockLine.value && receiving.isTyped()))

const markOrdered = once(async () => {
    if (!item.value || !orderForm.value.supplier_id) return
    try {
        await putTypedDetails()
        const answer = await inventoryLedger.markAsOrdered(item.value.id, orderForm.value)
        order.saved()
        item.value = answer
        toast?.success(tx('Marked as ordered'))
    } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
})

const markShipped = once(async () => {
    if (!item.value) return
    try {
        await putTypedDetails()
        const answer = await inventoryLedger.markAsShipped(item.value.id, shipForm.value)
        shipping.saved()
        item.value = answer
        toast?.success(tx('Marked as shipped'))
    } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
})

const markLineReceived = once(async () => {
    if (!item.value) return
    try {
        await putTypedDetails()
        item.value = await inventoryLedger.receiveWithoutStock(item.value.id)
        receiveOpen.value = false
        toast?.success(tx('Marked received'))
    } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
})

const receiveOrder = once(async () => {
    if (!item.value) return
    try {
        const before = JSON.stringify(receiveForm.value)
        await putTypedDetails()
        if (JSON.stringify(receiveForm.value) !== before || restUnanswered(item.value, receiveForm.value)) {
            toast?.success(tx('Item Details saved. Look at what you receive once more, then press the button again.'))
            return
        }
        const answer = await inventoryLedger.receiveOrder(item.value.id, receiveBody(item.value, receiveForm.value))
        item.value = answer.item
        receiveOpen.value = false
        toast?.success(stillToCome(answer.rest) ?? tx('Received and added to inventory'))
    } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
})

// Received with the wrong price: the only thing of it that can still be put right here.
const showPriceDialog = ref(false)
const correctPrice = once(async (price: number) => {
    if (!item.value) return
    try {
        item.value = await inventoryLedger.updateWantedItem(item.value.id, { order_cost_gross: price })
        showPriceDialog.value = false
        toast?.success(tx('Price corrected'))
    } catch (e) { toast?.error(errorMessage(e, tx('Failed'))) }
})

const askToDelete = async () => {
    if (!item.value) return
    const sure = await askFirst({
        title: tx('Remove {0} from the shopping list?', [wantedItemName(item.value)]),
        description: tx('Your stock does not change. This cannot be undone.'),
        confirmLabel: tx('Remove from the list'),
    })
    if (sure) await deleteItem()
}
const deleteItem = once(async () => {
    if (!item.value) return
    try {
        await inventoryLedger.deleteWantedItem(item.value.id)
        await withoutAsking(() => router.push('/inventory/shopping-list'))
    } catch (e) { toast?.error(errorMessage(e, tx('Failed to delete'))) }
})

// --- status config ---
// Which steps the item went through (#624): a step it skipped -- received
// straight from the list, say -- is not shown as done.
const timeline = computed(() => (item.value ? wantedStatusTimeline(item.value) : []))
const stepReached = (state: WantedTimelineState) => state === 'done' || state === 'current'

const priorityConfig: Record<string, { label: string; badge: string }> = {
    low:    { label: tx('Low'),    badge: 'bg-muted text-muted-foreground' },
    normal: { label: tx('Normal'), badge: 'bg-neutral/15 text-neutral' },
    high:   { label: tx('High'),   badge: 'bg-warn/15 text-warn' },
    urgent: { label: tx('Urgent'), badge: 'bg-bad/15 text-destructive' },
}

// The app's one date format, in the browser's locale (lib/dates).
const formatDate = (d?: string) => formatAppDate(d)
const formatCurrency = (v?: number | null) => (v == null || isNaN(v)) ? '–' : shownMoney(v)
</script>

<template>
    <div class="w-full py-6 max-w-3xl space-y-6">
        <!-- Back -->
        <NuxtLink to="/inventory/shopping-list" class="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground w-fit pointer-coarse:min-h-10">
            <Icon name="lucide:arrow-left" class="h-4 w-4" /> Back to Shopping List
        </NuxtLink>

        <!-- Loading -->
        <div v-if="loading" class="flex items-center justify-center py-20">
            <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
        </div>

        <!-- Error -->
        <Alert v-else-if="error" variant="destructive">
            <Icon name="lucide:triangle-alert" class="h-4 w-4" />
            <AlertTitle>Error</AlertTitle>
            <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <template v-else-if="item">
            <!-- Header -->
            <div class="flex items-start justify-between gap-4">
                <div class="min-w-0">
                    <h1 class="text-2xl font-bold tracking-tight">
                        {{ item.custom_name || item.product_name || 'Shopping List Item' }}
                    </h1>
                    <div class="flex items-center gap-2 mt-1">
                        <Badge :class="priorityConfig[item.priority]?.badge">{{ priorityConfig[item.priority]?.label }}</Badge>
                        <Badge variant="outline">{{ tx(item.category || 'Other') }}</Badge>
                        <Badge v-if="item.status === 'cancelled'" variant="secondary">Cancelled</Badge>
                        <span class="text-sm text-muted-foreground">{{ item.quantity }} {{ item.unit }}</span>
                    </div>
                </div>
                <Button
                    v-if="canDelete" variant="ghost" size="icon" title="Remove from shopping list"
                    class="text-destructive hover:text-destructive hover:bg-destructive/10"
                    :disabled="saving" @click="askToDelete">
                    <Icon name="lucide:trash" class="h-4 w-4" />
                </Button>
            </div>

            <Alert v-if="readOnly" data-testid="shopping-list-item-read-only">
                <Icon name="lucide:triangle-alert" class="h-4 w-4" />
                <AlertTitle>Read-only account</AlertTitle>
                <AlertDescription>
                    You can look at this item, but a viewer cannot order, receive, change or remove it.
                </AlertDescription>
            </Alert>

            <!-- A received or cancelled item: nothing left to do on it (#607). -->
            <Alert v-else-if="closed" data-testid="shopping-list-item-closed">
                <Icon name="lucide:info" class="h-4 w-4" />
                <AlertTitle>{{ item.status === 'received' ? 'Received' : 'Cancelled' }}</AlertTitle>
                <AlertDescription>
                    <template v-if="item.status === 'received' && onStockLedger">
                        This item was received{{ item.received_at ? ` on ${formatDate(item.received_at)}` : '' }}
                        and its purchase is on the stock ledger, so it is shown as it was received
                        and kept as the record of that order: it cannot be deleted.
                    </template>
                    <template v-else-if="item.status === 'received'">
                        This item was received{{ item.received_at ? ` on ${formatDate(item.received_at)}` : '' }}
                        with nothing on the stock ledger, so it is shown as it was received.
                    </template>
                    <template v-else>
                        This item was cancelled, so it is shown as it was.
                    </template>
                </AlertDescription>
            </Alert>

            <!-- Product Card (if linked) -->
            <Card
v-if="linkedProduct" class="cursor-pointer hover:border-primary/50 transition-colors"
                @click="router.push(`/products/${linkedProduct.id}`)">
                <CardContent class="pt-4 flex items-center gap-4">
                    <div v-if="linkedProductImage" class="w-20 h-20 rounded-lg overflow-hidden border bg-white flex-shrink-0">
                        <img
:src="linkedProductImage" :alt="linkedProduct.name ?? ''"
                            class="w-full h-full object-contain" loading="lazy" />
                    </div>
                    <div v-else class="w-20 h-20 rounded-lg border bg-muted flex items-center justify-center flex-shrink-0">
                        <Icon name="lucide:package" class="h-8 w-8 text-muted-foreground" />
                    </div>
                    <div class="flex-1 min-w-0">
                        <div class="font-semibold flex items-center gap-2">
                            {{ linkedProduct.name }}
                            <Icon name="lucide:external-link" class="h-3 w-3 text-muted-foreground" />
                        </div>
                        <div class="text-sm text-muted-foreground">{{ item.supplier_name }}</div>
                        <div v-if="linkedProduct.price" class="text-sm font-medium mt-1" data-testid="shopping-list-item-product-price">
                            {{ linkedProductPrice }}
                            <span v-if="linkedProduct.package_size" class="text-muted-foreground font-normal">
                                / {{ productPackLabel(linkedProduct) }}
                            </span>
                            <span v-if="linkedProductPriceEur" class="text-muted-foreground font-normal" data-testid="shopping-list-item-product-price-eur">
                                {{ linkedProductPriceEur }}
                            </span>
                        </div>
                    </div>
                </CardContent>
            </Card>

            <!-- Status Timeline -->
            <Card>
                <CardHeader class="pb-3">
                    <CardTitle class="text-base">Status</CardTitle>
                </CardHeader>
                <CardContent>
                    <div class="flex items-start gap-0">
                        <template v-for="(step, idx) in timeline" :key="step.key">
                            <div class="flex flex-col items-center gap-1" :data-testid="`status-step-${step.key}`" :data-state="step.state">
                                <div
class="w-9 h-9 rounded-full flex items-center justify-center border-2 transition-colors"
                                    :class="stepReached(step.state)
                                        ? 'border-primary bg-primary text-primary-foreground'
                                        : step.state === 'skipped'
                                            ? 'border-dashed border-muted-foreground/40 bg-background text-muted-foreground/60'
                                            : 'border-muted bg-background text-muted-foreground'">
                                    <Icon :name="step.icon" class="h-4 w-4" />
                                </div>
                                <span class="text-xs text-center" :class="stepReached(step.state) ? 'font-medium' : 'text-muted-foreground'">
                                    {{ step.label }}
                                </span>
                                <span v-if="step.state === 'skipped'" class="text-[10px] leading-none text-muted-foreground">skipped</span>
                            </div>
                            <div
v-if="idx < timeline.length - 1" class="flex-1 h-0.5 mt-[17px] mx-1 transition-colors"
                                :class="stepReached(timeline[idx + 1].state) ? 'bg-primary' : 'bg-muted'" />
                        </template>
                    </div>
                </CardContent>
            </Card>

            <!-- Workflow: Mark as Ordered -->
            <Card v-if="!readOnly && item.status === 'wanted'">
                <CardHeader class="pb-3">
                    <CardTitle class="text-base flex items-center gap-2">
                        <Icon name="lucide:clock" class="h-4 w-4 text-malt" />
                        Mark as Ordered
                    </CardTitle>
                </CardHeader>
                <CardContent class="space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Supplier *</Label>
                            <Select v-model="orderForm.supplier_id">
                                <SelectTrigger>
                                    <SelectValue placeholder="Select supplier" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="s in supplierOptions" :key="s.id" :value="s.id">{{ s.name }}</SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                        <div class="space-y-1.5">
                            <Label>Order Reference</Label>
                            <Input v-model="orderForm.order_reference" placeholder="e.g. ORD-12345" />
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Order Cost with VAT (€)</Label>
                            <Input v-model.number="orderForm.order_cost_gross" type="number" min="0" step="0.01" placeholder="0.00" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Notes</Label>
                            <Input v-model="orderForm.notes" placeholder="Optional" />
                        </div>
                    </div>
                    <Button :disabled="saving || !orderForm.supplier_id" class="w-full" @click="markOrdered">
                        <Icon name="lucide:clock" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Mark as Ordered' }}
                    </Button>
                </CardContent>
            </Card>

            <!-- Workflow: Mark as Shipped -->
            <Card v-if="!readOnly && item.status === 'ordered'">
                <CardHeader class="pb-3">
                    <CardTitle class="text-base flex items-center gap-2">
                        <Icon name="lucide:truck" class="h-4 w-4 text-water" />
                        Mark as Shipped
                    </CardTitle>
                </CardHeader>
                <CardContent class="space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Tracking Number</Label>
                            <Input v-model="shipForm.tracking_number" placeholder="e.g. 1Z999AA…" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Expected Delivery</Label>
                            <Input v-model="shipForm.expected_delivery" type="date" />
                        </div>
                    </div>
                    <div class="space-y-1.5">
                        <Label>Notes</Label>
                        <Input v-model="shipForm.notes" placeholder="Optional" />
                    </div>
                    <Button :disabled="saving" class="w-full" @click="markShipped">
                        <Icon name="lucide:truck" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Mark as Shipped' }}
                    </Button>
                </CardContent>
            </Card>

            <!-- Workflow: Receive (from wanted and ordered too, #613) -->
            <Card v-if="canReceive">
                <CardHeader class="pb-3">
                    <CardTitle class="text-base flex items-center gap-2">
                        <Icon name="lucide:circle-check" class="h-4 w-4 text-good" />
                        Receive Order
                    </CardTitle>
                </CardHeader>
                <!-- Not goods (#701.2, #715.3): marked received, no stock item -->
                <CardContent v-if="nonStockLine" class="space-y-3" data-testid="shopping-list-item-mark-received">
                    <p class="text-sm text-muted-foreground">
                        A {{ item.category }} line is not goods: it is marked received with no inventory item.
                    </p>
                    <Button variant="outline" class="w-full" :disabled="saving" @click="markLineReceived">
                        <Icon name="lucide:circle-check" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Mark received' }}
                    </Button>
                </CardContent>
                <CardContent v-else-if="!showReceiveForm" class="space-y-3">
                    <p class="text-sm text-muted-foreground">
                        Already arrived? It can be received without marking it
                        {{ item.status === 'wanted' ? 'ordered or shipped' : 'shipped' }} first.
                    </p>
                    <Button variant="outline" class="w-full" @click="receiveOpen = true">
                        <Icon name="lucide:circle-check" class="h-4 w-4 mr-2" />
                        Receive now
                    </Button>
                </CardContent>
                <CardContent v-else class="space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Received Quantity *</Label>
                            <Input v-model.number="receiveForm.received_quantity" type="number" min="0" step="any" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Unit</Label>
                            <Select v-model="receiveForm.unit">
                                <SelectTrigger><SelectValue /></SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="u in shoppingListUnitChoices(receiveForm.unit)" :key="u" :value="u">{{ u }}</SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                    </div>
                    <ReceiveRestQuestion v-model:form="receiveForm" :item="item" />
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Unit Cost with VAT (€) *</Label>
                            <Input v-model.number="receiveForm.unit_cost" type="number" min="0" step="0.01" />
                            <ReceiveCostNote :item="item" :form="receiveForm" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Lot Number</Label>
                            <Input v-model="receiveForm.lot_number" placeholder="Optional" />
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Expiry Date</Label>
                            <Input v-model="receiveForm.expiry_date" type="date" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Storage Location</Label>
                            <Input v-model="receiveForm.storage_location" placeholder="e.g. Freezer" />
                        </div>
                    </div>
                    <div v-if="!item.stock_item_id" class="flex items-center gap-2">
                        <Checkbox id="create-stock" v-model:checked="receiveForm.create_stock_item" />
                        <Label for="create-stock" class="font-normal cursor-pointer">Create inventory item if missing</Label>
                    </div>
                    <div v-if="receiveForm.create_stock_item && !item.stock_item_id" class="space-y-1.5">
                        <Label>Inventory Item Name</Label>
                        <Input v-model="receiveForm.stock_item_name" />
                        <p class="text-xs text-muted-foreground">
                            If you already have an item with this name, the amount is added to it.
                        </p>
                    </div>
                    <Button :disabled="saving || !receiveForm.received_quantity || restUnanswered(item, receiveForm)" class="w-full" @click="receiveOrder">
                        <Icon name="lucide:circle-check" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Receive & Add to Inventory' }}
                    </Button>
                </CardContent>
            </Card>

            <!-- Order / Shipping audit info (read-only when past that stage) -->
            <Card v-if="item.ordered_at || item.shipped_at || item.received_at">
                <CardHeader class="pb-3">
                    <CardTitle class="text-base">Order History</CardTitle>
                </CardHeader>
                <CardContent>
                    <dl class="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
                        <template v-if="item.ordered_at">
                            <dt class="text-muted-foreground">Ordered</dt>
                            <dd>{{ formatDate(item.ordered_at) }}</dd>
                            <dt class="text-muted-foreground">Supplier</dt>
                            <dd>{{ item.supplier_name || '–' }}</dd>
                            <dt class="text-muted-foreground">Order Ref.</dt>
                            <dd>{{ item.order_reference || '–' }}</dd>
                        </template>
                        <template v-if="item.ordered_at || item.received_at">
                            <dt class="text-muted-foreground">Order Cost with VAT</dt>
                            <dd>{{ formatMoney(rowPriceWithVat(item)) }}</dd>
                        </template>
                        <template v-if="item.shipped_at">
                            <dt class="text-muted-foreground">Shipped</dt>
                            <dd>{{ formatDate(item.shipped_at) }}</dd>
                            <dt class="text-muted-foreground">Tracking No.</dt>
                            <dd>{{ item.tracking_number || '–' }}</dd>
                            <dt class="text-muted-foreground">Expected Delivery</dt>
                            <dd>{{ item.expected_delivery ? formatDate(item.expected_delivery) : '–' }}</dd>
                        </template>
                        <template v-if="item.received_at">
                            <dt class="text-muted-foreground">Received</dt>
                            <dd>{{ formatDate(item.received_at) }}</dd>
                            <dt class="text-muted-foreground">Qty Received</dt>
                            <dd>{{ item.received_quantity }} {{ item.received_unit || item.unit }}</dd>
                            <!-- The stock item the purchase went to (#613); rows
                                 received before then do not know it. -->
                            <template v-if="item.stock_item_id">
                                <dt class="text-muted-foreground">Inventory Item</dt>
                                <dd>
                                    <NuxtLink
                                        :to="`/inventory/items/${item.stock_item_id}`"
                                        data-testid="shopping-list-item-stock-item"
                                        class="relative inline-block text-primary hover:underline pointer-coarse:after:absolute pointer-coarse:after:-inset-y-3 pointer-coarse:after:inset-x-0">{{ item.stock_item_name || 'Open in inventory' }}</NuxtLink>
                                </dd>
                            </template>
                        </template>
                    </dl>
                    <Button
                        v-if="!readOnly && item.status === 'received'" variant="outline" size="sm" class="mt-4"
                        :disabled="saving" @click="showPriceDialog = true">
                        Correct price
                    </Button>
                </CardContent>
            </Card>
            <OrderPriceDialog v-if="showPriceDialog" v-model:open="showPriceDialog" :item="item" :busy="saving" @submit="correctPrice" />

            <!-- Edit Details -->
            <Card>
                <CardHeader class="pb-3">
                    <CardTitle class="text-base">Item Details</CardTitle>
                </CardHeader>
                <!-- A viewer reads the details; the form is a writer's (#589),
                     and only while the item is still open (#607). -->
                <CardContent v-if="detailsAsText">
                    <dl class="grid grid-cols-2 gap-x-6 gap-y-3 text-sm" data-testid="shopping-list-item-details">
                        <dt class="text-muted-foreground">Quantity</dt>
                        <dd>{{ item.quantity }} {{ item.unit }}</dd>
                        <dt class="text-muted-foreground">Priority</dt>
                        <dd>{{ priorityConfig[item.priority]?.label ?? item.priority }}</dd>
                        <dt class="text-muted-foreground">Est. Cost</dt>
                        <dd>{{ formatCurrency(item.estimated_cost) }}</dd>
                        <dt class="text-muted-foreground">Reason</dt>
                        <dd>{{ wantedReason(item) || '–' }}</dd>
                        <dt class="text-muted-foreground">Notes</dt>
                        <dd class="whitespace-pre-line">{{ item.notes || '–' }}</dd>
                    </dl>
                </CardContent>
                <CardContent v-else class="space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Quantity</Label>
                            <Input v-model.number="editForm.quantity" type="number" min="0" step="0.001" />
                        </div>
                        <div class="space-y-1.5">
                            <Label>Unit</Label>
                            <Select v-model="editForm.unit">
                                <SelectTrigger><SelectValue /></SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="u in shoppingListUnitChoices(editForm.unit)" :key="u" :value="u">{{ u }}</SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div class="space-y-1.5">
                            <Label>Priority</Label>
                            <Select v-model="editForm.priority">
                                <SelectTrigger><SelectValue /></SelectTrigger>
                                <SelectContent>
                                    <SelectItem v-for="p in ['low','normal','high','urgent']" :key="p" :value="p">
                                        {{ priorityConfig[p]?.label }}
                                    </SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                        <div class="space-y-1.5">
                            <Label>Est. Cost with VAT (€)</Label>
                            <Input v-model.number="editForm.estimated_cost" type="number" min="0" step="0.01" placeholder="0.00" />
                        </div>
                    </div>
                    <!-- What was paid can be corrected until it is received (#226). -->
                    <div v-if="item.status !== 'wanted'" class="space-y-1.5">
                        <Label for="order-cost-gross">Order Cost with VAT (€)</Label>
                        <Input
                            id="order-cost-gross" v-model.number="editForm.order_cost_gross" type="number" min="0" step="0.01"
                            placeholder="0.00" />
                    </div>
                    <div class="space-y-1.5">
                        <Label>Reason</Label>
                        <Input v-model="editForm.reason" placeholder="Why is this needed?" />
                    </div>
                    <div class="space-y-1.5">
                        <Label>Notes</Label>
                        <Textarea v-model="editForm.notes" rows="3" placeholder="Any additional notes…" />
                    </div>
                    <Button :disabled="saving" class="w-full" @click="saveDetails">
                        <Icon name="lucide:save" class="h-4 w-4 mr-2" />
                        {{ saving ? 'Saving…' : 'Save Changes' }}
                    </Button>
                </CardContent>
            </Card>
        </template>
    </div>
</template>
