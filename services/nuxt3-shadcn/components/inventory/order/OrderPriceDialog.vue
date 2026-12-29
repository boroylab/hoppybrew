<script setup lang="ts">
/**
 * Correct price: what a line that has been received really cost, with VAT.
 * Orders and Spending read the line's price; the cost of its stock goes along
 * when it was the same, which the server says of the row
 * (`stock_cost_follows`). Save is an event with the price; the page saves it.
 */
import { computed, ref, watch } from 'vue'
import type { WantedItem } from '~/composables/useInventoryLedger'
import { orderItemName } from '~/composables/orderDetail'
import { formatMoney, isMoneyBack, rowPriceWithVat } from '~/composables/orderTotals'
import { useUnsavedForm } from '~/lib/unsavedForms'
import { tx } from '@/lib/translate'

const props = defineProps<{ item: WantedItem | null; busy?: boolean }>()
const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{ submit: [price: number] }>()

const form = ref<{ price: number | '' | null }>({ price: null })
watch(open, (shown) => {
    if (!shown || !props.item) return
    const price = rowPriceWithVat(props.item)
    form.value = { price: price === null ? null : Math.abs(price) }
}, { immediate: true })
useUnsavedForm(() => form.value, () => open.value)

const typed = computed(() => (typeof form.value.price === 'number' && form.value.price >= 0 ? form.value.price : null))
const stockNote = computed(() => {
    const item = props.item
    if (!item?.on_stock_ledger) return tx('Nothing of this line is in stock: only the order and Spending change.')
    return item.stock_cost_follows
        ? tx('The cost of what came into stock changes with it.')
        : tx('What came into stock keeps its own cost, {0}. You can correct that purchase in the item\'s history.', [formatMoney(item.stock_cost ?? 0)])
})
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-md">
            <DialogHeader>
                <DialogTitle>Correct price</DialogTitle>
                <DialogDescription>{{ item ? orderItemName(item) : '' }}</DialogDescription>
            </DialogHeader>
            <form id="order-price" class="space-y-1.5" @submit.prevent="typed !== null && !busy && emit('submit', typed)">
                <Label for="order-line-price">
                    {{ item && isMoneyBack(item) ? tx('Money back, with VAT (€)') : tx('What the line cost, with VAT (€)') }}
                </Label>
                <Input id="order-line-price" v-model.number="form.price" type="number" min="0" step="0.01" />
                <p class="text-xs text-muted-foreground" data-testid="order-price-stock">{{ stockNote }}</p>
            </form>
            <DialogFooter>
                <Button variant="outline" @click="open = false">Cancel</Button>
                <Button type="submit" form="order-price" :disabled="busy || typed === null">Save price</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
