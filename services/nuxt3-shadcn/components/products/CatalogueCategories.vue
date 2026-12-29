<script setup lang="ts">
/**
 * The categories, with how many products each has under the other choices
 * (#416): a column beside the list, or rows of chips to push sideways on a
 * phone. The chosen one is open to its parts.
 */
import { computed, nextTick, ref, watch } from 'vue'
import type { ProductTaxonomy, ProductTaxonomyCategory } from '@/composables/useSupplierProducts'
import { humanizeTaxonomyKey } from '@/composables/productTaxonomy'
import { productWord } from '@/lib/productWords'

const props = defineProps<{
  tree?: ProductTaxonomy | null
  /** The chosen category and part of it; empty: everything. */
  group: string
  subcategory: string
}>()
const emit = defineEmits<{ choose: [group: string, subcategory: string] }>()

/** The chosen one stays, with 0, when nothing in it is left. */
const categories = computed<ProductTaxonomyCategory[]>(() => {
  const list = props.tree?.categories ?? []
  return !props.group || list.some((one) => one.key === props.group)
    ? list
    : [...list, { key: props.group, label: humanizeTaxonomyKey(props.group), count: 0, subcategories: [] }]
})
const open = computed(() => categories.value.find((one) => one.key === props.group))
const parts = computed(() => {
  const list = open.value?.subcategories ?? []
  return !props.subcategory || list.some((one) => one.key === props.subcategory)
    ? list
    : [...list, { key: props.subcategory, label: humanizeTaxonomyKey(props.subcategory), count: 0 }]
})

// On a phone the chosen one may be off the side of the row.
const chips = ref<HTMLElement | null>(null)
watch(() => [props.group, props.subcategory, props.tree], async () => {
  await nextTick()
  for (const on of chips.value?.querySelectorAll<HTMLElement>('[aria-pressed="true"]') ?? []) {
    const line = on.parentElement!
    line.scrollLeft = on.offsetLeft - line.offsetLeft - (line.clientWidth - on.offsetWidth) / 2
  }
}, { immediate: true, flush: 'post' })

const row = 'flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left transition-colors pointer-coarse:min-h-11'
const chip = 'inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-sm transition-colors pointer-coarse:min-h-11'
const chosen = 'bg-primary font-semibold text-primary-foreground hover:bg-primary/90'
</script>

<template>
  <nav aria-label="Product categories" data-testid="catalogue-categories">
    <!-- Beside the list -->
    <div class="hidden lg:block">
      <h2 class="mb-2 px-3 text-lg font-semibold">Categories</h2>
      <ul class="space-y-0.5">
        <li>
          <button
            type="button" :class="[row, group ? 'hover:bg-accent' : chosen]" :aria-current="group ? undefined : 'true'"
            @click="emit('choose', '', '')">
            <span>Everything</span><span class="tabular-nums">{{ tree?.total ?? 0 }}</span>
          </button>
        </li>
        <li v-for="one in categories" :key="one.key" :data-category="one.key">
          <button
            type="button" :class="[row, group === one.key && !subcategory ? chosen : 'hover:bg-accent', group === one.key && 'font-semibold']"
            :aria-expanded="group === one.key" :aria-current="group === one.key && !subcategory ? 'true' : undefined"
            @click="emit('choose', one.key, '')">
            <span class="min-w-0">{{ productWord(one.label) }}</span><span class="tabular-nums">{{ one.count }}</span>
          </button>
          <ul v-if="group === one.key && parts.length" class="my-1 ml-4 space-y-0.5 border-l pl-2">
            <li v-for="part in parts" :key="part.key" :data-subcategory="part.key">
              <button
                type="button" :class="[row, 'text-sm', subcategory === part.key ? chosen : 'hover:bg-accent']"
                :aria-current="subcategory === part.key ? 'true' : undefined" @click="emit('choose', one.key, part.key)">
                <span class="min-w-0">{{ productWord(part.label) }}</span><span class="tabular-nums">{{ part.count }}</span>
              </button>
            </li>
          </ul>
        </li>
      </ul>
    </div>

    <!-- Over it on a phone -->
    <div ref="chips" class="space-y-2 lg:hidden">
      <div class="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" data-chips data-testid="catalogue-chips">
        <button type="button" :class="[chip, group ? 'bg-card' : chosen]" :aria-pressed="!group" @click="emit('choose', '', '')">
          Everything <span class="tabular-nums opacity-75">{{ tree?.total ?? 0 }}</span>
        </button>
        <button
          v-for="one in categories" :key="one.key" type="button" :class="[chip, group === one.key ? chosen : 'bg-card']"
          :aria-pressed="group === one.key" @click="emit('choose', one.key, '')">
          {{ productWord(one.label) }} <span class="tabular-nums opacity-75">{{ one.count }}</span>
        </button>
      </div>
      <div v-if="parts.length" class="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" data-chips data-testid="catalogue-chips-parts">
        <button
          v-for="part in parts" :key="part.key" type="button" :class="[chip, subcategory === part.key ? chosen : 'bg-card']"
          :aria-pressed="subcategory === part.key" @click="emit('choose', group, subcategory === part.key ? '' : part.key)">
          {{ productWord(part.label) }} <span class="tabular-nums opacity-75">{{ part.count }}</span>
        </button>
      </div>
    </div>
  </nav>
</template>
