<script setup lang="ts">
/**
 * One thing the recipe asks for, and what the version uses for it: the thing
 * itself or a replacement, bought or from the shelf. "Change" opens the boxes.
 */
import { computed, ref } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { typedQuantity } from '@/composables/batchStockList'
import { formatResult } from '@/composables/useCalculators'
import type { MakeItMine } from '@/composables/useMakeItMine'
import { useYeastPitch } from '@/composables/useYeastPitch'
import { countedAmount, fromShelf as takenFrom, onShelf, partAmount, pitchKind, rowsOf, shelfUnit } from '@/lib/makeItMine/amounts'
import type { Resolved } from '@/lib/makeItMine/version'
import { STATE_CLASS, STATE_WORD, amountText, oldText, optionText, packsText, shelfText, shownName, stateOf, usedText } from '@/lib/makeItMine/words'
import { amountText as piecesText } from '@/lib/amountText'
import { tx } from '@/lib/translate'
import { PITCH_RATES, YEAST_PACKS } from '@/lib/yeastPitch'

const props = defineProps<{ line: Resolved; mine: MakeItMine }>()

const DOT = { fermentable: 'bg-malt', hop: 'bg-hop', yeast: 'bg-yeast', misc: 'bg-extra' } as const

const plan = computed(() => props.mine.plan.value!)
const need = computed(() => props.line.need)
const choice = computed(() => props.mine.choices.needs[need.value.id] ?? {})
const state = computed(() => stateOf(props.line))
const editing = ref(false)

const askedAmount = computed(() => {
  if (need.value.kind === 'yeast') return ''
  const [part] = need.value.options[0].parts
  const [row, ...more] = rowsOf(plan.value, need.value)
  const pieces = row && !more.length ? countedAmount(plan.value, { ...props.mine.choices, needs: {} }, need.value, row) : null
  if (pieces !== null) return piecesText(Number(pieces.toFixed(1)), String(row!.unit))
  return amountText(partAmount(plan.value, { ...props.mine.choices, needs: {} }, need.value, part), plan.value.groups[part.group].unit)
})
const asked = computed(() => {
  const times = rowsOf(plan.value, need.value).length
  return [askedAmount.value, times > 1 ? tx('in {0} additions', [times]) : ''].filter(Boolean).join(' ')
})
const used = computed(() => (props.line.option.fit === 'same' ? need.value.name : props.line.parts.map(({ group }) => shownName(group)).join(' + ')))

// One pack of liquid yeast and a starter instead of all the packs: the answer
// the recipe's and the batch's yeast cards show too (#299).
const { answer: pitch } = useYeastPitch(
  '/api/calculators/yeast-starter',
  { og: tx('Original Gravity'), volume: tx('Batch Volume') },
  () => ({
    og: plan.value.yeast_og,
    volume: props.mine.choices.litres,
    rate: PITCH_RATES[pitchKind(plan.value, need.value, props.line.parts[0].part)],
    pack: YEAST_PACKS.liquid,
  }),
  () => props.line.parts[0].liquid
)
function starterText(packs: number | null): string {
  if (!pitch.value?.starter_size_ml || packs === null) return ''
  const litres = formatResult(pitch.value.starter_size_ml / 1000, 1)
  if (packs <= 1) return tx('with a starter of {0} L', [litres])
  return packs >= pitch.value.packages ? tx('or 1 pack and a starter of {0} L', [litres]) : ''
}

const lines = computed(() => props.mine.way.value?.buying.parcels.flatMap(({ shop, lines: own }) => own.map((line) => ({ shop, line }))) ?? [])
const details = computed(() =>
  props.line.parts.map(({ group, offer, amount, shelf, liquid }) => {
    const inBeer = usedText(group, amount, liquid)
    // All of it from the shelf, or nothing to say about where from: the state says it.
    const words = [props.line.missing && inBeer === askedAmount.value ? '' : inBeer, liquid ? starterText(amount) : '']
    const taken = choice.value.shelf?.[`${group.kind}:${group.key}`]
    if (shelf > 0 && taken && offer) words.push(tx('{0} from your shelf', [shelfText(group, taken)]))
    const bought = offer && lines.value.find(({ line }) => line.offer.product_id === offer.product_id)
    if (bought) words.push(tx('buy {0} at {1}', [packsText(bought.line, group.unit), bought.shop.name]))
    else if (group.grocery && !shelf) words.push(tx('buy it at the supermarket'))
    const old = offer ? oldText(offer) : ''
    if (old) words.push(old)
    const text = words.filter(Boolean).join(' · ')
    return props.line.parts.length > 1 ? `${shownName(group)}: ${text}` : text
  })
)

/** A yeast whose shop does not say whether it is dry or liquid. */
const doubtful = computed(() => props.line.parts.find(({ offer }) => offer?.form_unknown)?.offer ?? null)

/** The options there is some of on the shelf, the one used first. */
const stocked = computed(() =>
  [props.line.option, ...need.value.options].filter((option) => option.parts.every(({ group }) => onShelf(plan.value, props.mine.choices, group, need.value.id) > 0))
)
/** The one a click can take from there: not one nobody can work the amount out of. */
const shelved = computed(() => stocked.value.find((option) => takenFrom(plan.value, props.mine.choices, need.value, option)))
const shelfLabel = computed(() => {
  if (!shelved.value) return ''
  const [part] = shelved.value.parts
  const group = plan.value.groups[part.group]
  return shelved.value.id === props.line.option.id || shelved.value.fit === 'same' ? tx('Use mine') : tx('Use my {0}', [shownName(group).toLowerCase()])
})
const mineOf = computed(() => shelved.value ?? stocked.value[0])
const have = computed(() => {
  if (!mineOf.value) return ''
  const { group } = mineOf.value.parts[0]
  return tx('You have {0}', [shelfText(plan.value.groups[group], onShelf(plan.value, props.mine.choices, group, need.value.id))])
})
const fromShelf = computed(() => Object.keys(choice.value.shelf ?? {}).length > 0)

// --- The boxes -----------------------------------------------------------------

const first = computed(() => props.line.parts[0])
const unit = computed(() => (first.value.liquid ? 'pkg' : first.value.group.unit))
const shown = (value: number | null) => (value === null ? '' : String(Number(value.toFixed(unit.value === 'kg' ? 3 : 1))))

/** The amount in the beer, kept as a share of the automatic one so that it follows the size. */
function setAmount(event: Event) {
  const typed = typedQuantity((event.target as HTMLInputElement).value)
  const now = first.value.amount
  if (!typed || !now) return
  props.mine.change(need.value, { ...choice.value, option: props.line.option.id, share: ((choice.value.share ?? 1) * typed) / now })
}
function setShelf(event: Event) {
  const typed = typedQuantity((event.target as HTMLInputElement).value)
  if (typed === null) return
  const key = first.value.part.group
  const taken = Math.min(typed, onShelf(plan.value, props.mine.choices, key, need.value.id))
  const others = Object.fromEntries(Object.entries(choice.value.shelf ?? {}).filter(([group]) => group !== key))
  const shelf = taken > 0 ? { ...others, [key]: taken } : others
  props.mine.change(need.value, { ...choice.value, shelf: Object.keys(shelf).length ? shelf : undefined })
}
</script>

<template>
  <li class="space-y-2 py-3" :data-testid="`need-${need.id}`">
    <div class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1 md:gap-x-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_14rem] md:items-center">
      <div class="min-w-0">
        <h3 class="flex items-baseline gap-2 font-medium">
          <span class="h-2.5 w-2.5 shrink-0 rounded-full" :class="DOT[need.kind]" aria-hidden="true" />
          <span class="min-w-0 break-words">{{ need.name }}</span>
        </h3>
        <p v-if="asked" class="pl-[1.125rem] text-sm text-muted-foreground">{{ asked }}</p>
      </div>
      <div class="order-last col-span-2 min-w-0 pl-[1.125rem] md:order-none md:col-span-1 md:pl-0">
        <p class="break-words text-sm">
          <template v-if="line.option.fit !== 'same'">{{ used }} · </template>
          <span class="font-semibold" :class="STATE_CLASS[state]" data-testid="need-state">{{ STATE_WORD[state] }}</span>
        </p>
        <p v-for="detail in details.filter(Boolean)" :key="detail" class="break-words text-sm text-muted-foreground">{{ detail }}</p>
        <p v-if="line.why.length && state === 'unbought'" class="break-words text-sm text-muted-foreground">{{ line.why.join(' ') }}</p>
        <div v-if="doubtful" class="text-sm" data-testid="yeast-form">
          <p class="text-warn">
            {{ doubtful.liquid ? 'The shop does not say whether this yeast is dry or liquid. It is counted as liquid.' : 'The shop does not say whether this yeast is dry or liquid. It is counted as a dry sachet.' }}
          </p>
          <Button variant="outline" size="sm" class="mt-1" @click="mine.countAsLiquid(doubtful.product_id, !doubtful.liquid)">
            {{ doubtful.liquid ? 'Count it as dry' : 'Count it as liquid' }}
          </Button>
        </div>
        <p v-if="line.option.note" class="break-words text-xs text-muted-foreground">{{ tx(line.option.note) }}</p>
        <p v-if="line.parts.some(({ part }) => part.factor === null)" class="text-sm text-warn">
          HoppyBrew cannot work out how much of this you need. Your version has no amount for it: add one before you brew.
        </p>
        <p v-if="!need.sure && line.option.fit === 'same'" class="text-xs text-muted-foreground">
          {{ line.parts[0].group.known ? 'Matched by its name. Check that it is the right one.' : 'HoppyBrew does not know this one, so it cannot look for it.' }}
        </p>
      </div>
      <div class="flex flex-wrap items-start justify-end gap-1">
        <Button v-if="fromShelf" variant="outline" size="sm" @click="mine.buyAll(need)">Buy it all</Button>
        <Button v-else-if="shelved" variant="outline" size="sm" :title="have" data-testid="use-mine" @click="mine.takeFromShelf(need, shelved.id)">{{ shelfLabel }}</Button>
        <Button variant="ghost" size="sm" :aria-expanded="editing" :aria-label="`Change ${need.name}`" @click="editing = !editing">
          Change
          <Icon name="lucide:chevron-down" class="ml-1 h-4 w-4 transition-transform" :class="editing ? 'rotate-180' : ''" aria-hidden="true" />
        </Button>
      </div>
    </div>

    <div v-if="editing" class="flex flex-wrap items-end gap-3 rounded-md bg-muted/40 p-3">
      <label v-if="need.options.length > 1" class="min-w-0 flex-[1_1_14rem] text-sm">
        <span class="mb-1 block text-muted-foreground">Use</span>
        <select
          class="h-10 w-full min-w-0 rounded-md border border-input bg-card px-2 text-sm dark:bg-secondary"
          :value="choice.option ?? ''"
          @change="mine.useOption(need, ($event.target as HTMLSelectElement).value || null)"
        >
          <option value="">Choose for me</option>
          <option v-for="option in need.options" :key="option.id" :value="option.id">{{ optionText(plan, mine.choices.shops, option, need.name) }}</option>
        </select>
      </label>
      <label v-if="first.amount" class="text-sm">
        <span class="mb-1 block text-muted-foreground">In the beer</span>
        <span class="flex items-center gap-2">
          <Input :model-value="shown(first.amount)" type="text" inputmode="decimal" autocomplete="off" class="h-10 w-24 text-right" @change="setAmount" />
          {{ unit === 'pkg' ? 'packs' : unit }}
        </span>
      </label>
      <label v-if="onShelf(plan, mine.choices, first.part.group, need.id) > 0" class="text-sm">
        <span class="mb-1 block text-muted-foreground">From your shelf</span>
        <span class="flex items-center gap-2">
          <Input :model-value="String(choice.shelf?.[first.part.group] ?? 0)" type="text" inputmode="decimal" autocomplete="off" class="h-10 w-24 text-right" @change="setShelf" />
          {{ shelfUnit(first.group) === 'pkg' ? 'packs' : shelfUnit(first.group) }}
        </span>
      </label>
      <p v-if="first.group.about && line.option.fit !== 'same'" class="basis-full text-xs text-muted-foreground">{{ tx(first.group.about) }}</p>
      <p v-if="have" class="basis-full text-xs text-muted-foreground">{{ have }} of {{ shownName(plan.groups[mineOf!.parts[0].group]).toLowerCase() }}.</p>
    </div>
  </li>
</template>
