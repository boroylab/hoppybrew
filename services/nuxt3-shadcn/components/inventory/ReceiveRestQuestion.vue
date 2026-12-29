<script setup lang="ts">
/**
 * Less arrived than was ordered (#271): is the rest still to come? Shown under
 * the received amount, in each place an order line is received; nothing when
 * all of it arrived.
 */
import { computed } from 'vue'
import type { ReceiveOrderInput, WantedItem } from '~/composables/useInventoryLedger'
import { rowPriceWithVat } from '@/composables/orderTotals'
import { missingText } from '@/composables/receiveRest'
import { tx } from '@/lib/translate'

const props = defineProps<{ item: WantedItem | null | undefined }>()
const form = defineModel<ReceiveOrderInput>('form', { required: true })

const missing = computed(() => missingText(props.item, form.value))
const hasCost = computed(() => !!props.item && rowPriceWithVat(props.item) != null)
const answers = computed(() => [
    { value: 'to_come' as const, label: tx('Still to come'), note: tx('It stays open on the same order.') },
    ...(hasCost.value
        ? [
            { value: 'not_paid' as const, label: tx('Not coming, and not paid for'), note: tx('The cost goes down to what arrived.') },
            { value: 'paid' as const, label: tx('Not coming, but paid for'), note: tx('The cost stays as it is.') },
        ]
        : [{ value: 'not_paid' as const, label: tx('Not coming'), note: '' }]),
])
</script>

<template>
    <fieldset v-if="missing" class="space-y-2 rounded-md border border-warn/40 p-3" data-testid="receive-rest">
        <legend class="px-1 text-sm font-medium">{{ tx('{0} missing', [missing]) }}</legend>
        <label v-for="answer in answers" :key="answer.value" class="flex min-h-10 cursor-pointer items-center gap-3 text-sm">
            <input
                v-model="form.rest" type="radio" name="receive-rest" :value="answer.value"
                class="h-4 w-4 shrink-0 accent-primary" />
            <span>
                <span class="block">{{ answer.label }}</span>
                <span v-if="answer.note" class="block text-xs text-muted-foreground">{{ answer.note }}</span>
            </span>
        </label>
    </fieldset>
</template>
