<script setup lang="ts">
import { plural } from '~/lib/plural'
import { errorMessage } from '~/lib/errors'
import { shownNumber } from '~/lib/numbers'
import { litreCosts, yearColumns } from '~/lib/spendingTrends'
import { formatMoney } from '~/composables/orderTotals'
import {
    spendingAmount,
    useSpending,
    type SpendingBasis,
    type SpendingFigures,
    type SpendingSummary,
} from '~/composables/useSpending'
import SpendingLitres from '~/components/inventory/spending/SpendingLitres.vue'
import SpendingPrices from '~/components/inventory/spending/SpendingPrices.vue'
import SpendingShares from '~/components/inventory/spending/SpendingShares.vue'
import SpendingYears from '~/components/inventory/spending/SpendingYears.vue'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

const router = useRouter()
const { fetchSpending } = useSpending()

const loading = ref(true)
const error = ref<string | null>(null)
const summary = ref<SpendingSummary | null>(null)
const basis = ref<SpendingBasis>('gross')

onMounted(async () => {
    try {
        summary.value = await fetchSpending()
    } catch (e) {
        error.value = errorMessage(e, tx('Failed to load spending'))
    } finally {
        loading.value = false
    }
})

const amount = (entry: SpendingFigures) => spendingAmount(entry, basis.value)

const sinceYear = computed(() => summary.value?.first_ordered_at?.slice(0, 4) ?? null)
const latestYear = computed(() => {
    const years = (summary.value?.by_year ?? []).filter(y => y.key !== 'Unknown')
    return years.length ? years[years.length - 1] : null
})
const yearsCounted = computed(() => (summary.value?.by_year ?? []).filter(y => y.key !== 'Unknown').length)

const thisYear = new Date().getFullYear()
const columns = computed(() => (summary.value ? yearColumns(summary.value, basis.value, thisYear) : []))

/** What a litre has cost by now, and the litres that is shared over. */
const litre = computed(() => {
    if (!summary.value) return null
    const cost = litreCosts(summary.value, basis.value, 'everything', thisYear).at(-1)?.cost ?? null
    return { cost, litres: summary.value.brewed.by_year.reduce((sum, year) => sum + year.litres, 0) }
})

// The year pressed in the chart: the lists below it are of that year only.
const year = ref<number | null>(null)
const listed = computed(() =>
    summary.value?.by_year.find(entry => entry.key === String(year.value)) ?? summary.value
)
const listedTotal = computed(() => {
    const chosen = columns.value.find(column => column.year === year.value)
    if (chosen) return tx('Only {0}: {1}', [chosen.year, formatMoney(chosen.total)])
    return tx('All years: {0}', [formatMoney(summary.value ? amount(summary.value.all_time) : 0)])
})
</script>

<template>
    <div class="w-full py-6 space-y-6">
        <header class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div class="flex items-center gap-3">
                <Button
                    variant="ghost" size="icon" aria-label="Back to orders"
                    @click="router.push('/inventory/orders')">
                    <Icon name="lucide:arrow-left" class="w-5 h-5" />
                </Button>
                <div>
                    <h1 class="text-3xl font-bold tracking-tight">Spending</h1>
                    <p class="text-muted-foreground">
                        What brewing has cost<span v-if="sinceYear"> since {{ sinceYear }}</span>, from your orders
                    </p>
                </div>
            </div>
            <div class="flex gap-2" role="group" aria-label="Amounts">
                <Button :variant="basis === 'gross' ? 'default' : 'outline'" size="sm" :aria-pressed="basis === 'gross'" @click="basis = 'gross'">
                    Incl. VAT
                </Button>
                <Button :variant="basis === 'ex_vat' ? 'default' : 'outline'" size="sm" :aria-pressed="basis === 'ex_vat'" @click="basis = 'ex_vat'">
                    Excl. VAT
                </Button>
            </div>
        </header>

        <div v-if="loading" class="flex items-center justify-center py-12">
            <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>

        <Card v-else-if="error" class="border-destructive">
            <CardContent class="pt-6 text-destructive">{{ error }}</CardContent>
        </Card>

        <Card v-else-if="!summary || summary.all_time.lines === 0" class="text-center py-12">
            <CardContent>
                <Icon name="lucide:chart-column" class="mx-auto h-12 w-12 text-muted-foreground mb-4" />
                <h3 class="text-lg font-semibold mb-2">Nothing spent yet</h3>
                <p class="text-muted-foreground">Orders with a cost show up here once they are ordered.</p>
            </CardContent>
        </Card>

        <template v-else>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <Card>
                    <CardHeader class="pb-2">
                        <CardTitle class="text-sm font-medium text-muted-foreground">All time</CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div class="text-2xl font-bold" data-test="all-time">{{ formatMoney(amount(summary.all_time)) }}</div>
                        <div class="text-xs text-muted-foreground mt-1 space-y-0.5">
                            <div>excl. VAT: {{ formatMoney(summary.all_time.ex_vat) }}, VAT: {{ formatMoney(summary.all_time.vat) }}</div>
                            <div>{{ plural(summary.all_time.orders, 'order') }}, {{ plural(summary.all_time.lines, 'line') }}</div>
                            <div v-if="summary.pending.orders > 0" data-test="pending">
                                {{ summary.pending.orders }} not received yet: {{ formatMoney(amount(summary.pending)) }}
                            </div>
                        </div>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader class="pb-2">
                        <CardTitle class="text-sm font-medium text-muted-foreground">
                            {{ latestYear ? latestYear.label : 'This year' }}
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div class="text-2xl font-bold">{{ latestYear ? formatMoney(amount(latestYear)) : '–' }}</div>
                        <div v-if="yearsCounted > 1" class="text-xs text-muted-foreground mt-1">
                            {{ formatMoney(amount(summary.all_time) / yearsCounted) }} a year on average over the {{ yearsCounted }} years with orders
                        </div>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader class="pb-2">
                        <CardTitle class="text-sm font-medium text-muted-foreground">A litre so far</CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div class="text-2xl font-bold" data-test="litre">{{ formatMoney(litre?.cost) }}</div>
                        <div class="text-xs text-muted-foreground mt-1">
                            {{ litre?.litres ? tx('{0} L brewed', [shownNumber(litre.litres, { atMost: 0 })]) : tx('Nothing brewed yet') }}
                        </div>
                    </CardContent>
                </Card>
            </div>

            <p v-if="summary.uncosted_lines > 0" class="text-sm text-muted-foreground" data-test="uncosted">
                <Icon name="lucide:info" class="w-4 h-4 inline mr-1" />
                {{ summary.uncosted_lines === 1 ? '1 ordered item has no cost and is not in these totals.' : `${summary.uncosted_lines} ordered items have no cost and are not in these totals.` }}
            </p>

            <Card>
                <CardHeader class="pb-2">
                    <CardTitle class="text-base flex items-center gap-2">
                        <Icon name="lucide:calendar" class="w-4 h-4" />Per year
                    </CardTitle>
                    <p class="text-sm text-muted-foreground">Press a year to see only that year in the three cards below it.</p>
                </CardHeader>
                <CardContent>
                    <SpendingYears v-model="year" :columns="columns" />
                </CardContent>
            </Card>

            <section v-if="listed" class="space-y-3" aria-labelledby="listed-years">
                <div class="flex min-h-9 flex-wrap items-center gap-x-4 gap-y-2">
                    <h2 id="listed-years" class="text-lg font-semibold" aria-live="polite" data-test="listed">{{ listedTotal }}</h2>
                    <Button v-if="year !== null" variant="outline" size="sm" @click="year = null">Show all years</Button>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4 items-start">
                    <SpendingShares :title="tx('Per category')" icon="lucide:layers" :entries="listed.by_group" :basis="basis" />
                    <SpendingShares :title="tx('Per supplier')" icon="lucide:store" :entries="listed.by_supplier" :basis="basis" suppliers />
                    <SpendingShares :title="tx('Per country')" icon="lucide:globe" :entries="listed.by_country" :basis="basis" />
                </div>
            </section>

            <SpendingLitres :summary="summary" :basis="basis" :this-year="thisYear" />
            <SpendingPrices :things="summary.bought_again" :basis="basis" />
        </template>
    </div>
</template>
