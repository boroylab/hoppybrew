<script setup lang="ts">
/**
 * The hops (#233), salts and acid (#403) that go into the mash, to tick on the
 * Mashing card. The hops used to be on the list of the boil, so the ticks are
 * kept where they were.
 */
import { Checkbox } from '@/components/ui/checkbox'
import type { BoilAddition, BrewDayState } from '@/composables/brewDay'

defineProps<{
  state: BrewDayState
  additions: BoilAddition[]
}>()
</script>

<template>
  <div v-if="additions.length" class="mt-3">
    <p class="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
      To add to the mash
    </p>
    <div class="space-y-1.5">
      <label
        v-for="add in additions"
        :key="add.key"
        class="flex cursor-pointer items-center justify-between gap-2 rounded-md bg-muted/40 px-3 py-2"
      >
        <span class="flex items-center gap-2.5">
          <Checkbox
            :checked="!!state.boilAdditionsDone[add.key]"
            @update:checked="(v) => (state.boilAdditionsDone[add.key] = !!v)"
          />
          <span
            class="text-sm font-medium"
            :class="state.boilAdditionsDone[add.key] ? 'text-muted-foreground line-through' : ''"
          >{{ add.name }}</span>
        </span>
        <span class="text-sm font-medium tabular-nums">{{ add.amount }}</span>
      </label>
    </div>
  </div>
</template>
