<script setup lang="ts">
/**
 * Under the warning that a beer stopped too high: what to do about it, and the
 * way out for a brewer who knows that this gravity is right. Said once, it is
 * kept with the batch, and the warnings are gone on every page.
 */
import { computed } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { useRightFinalGravity, type FermentationState } from '@/composables/useFermentationState'
import { tx } from '@/lib/translate'
import { fromServer } from '@/lib/translateServer'

const props = defineProps<{
  batchId: number | string
  state: FermentationState
  /** Bottled already: what to do about it is in the warning above. */
  bottled?: boolean
  readOnly?: boolean
}>()
const emit = defineEmits<{ changed: [] }>()

const { saving, sayRight, takeBack } = useRightFinalGravity(() => props.batchId)
const gravity = computed(() => props.state.gravity?.toFixed(3) ?? null)

async function right() {
  if (props.state.gravity !== null && (await sayRight(props.state.gravity))) emit('changed')
}
async function back() {
  if (await takeBack()) emit('changed')
}
</script>

<template>
  <div class="space-y-3 text-sm" data-testid="high-final-gravity">
    <p v-if="state.advice && !bottled" data-testid="stuck-advice">{{ fromServer(state.advice) }}</p>
    <div v-if="state.can_be_right && gravity && !readOnly" class="space-y-2">
      <p class="text-muted-foreground">
        {{ tx('Some beers are meant to stop high: after a warm mash, with a yeast that leaves a lot of sugar, or without alcohol. Only say so if you know it.') }}
      </p>
      <Button
        type="button"
        variant="outline"
        class="h-auto min-h-11 w-full whitespace-normal py-2 sm:w-auto"
        :disabled="saving"
        data-testid="fg-is-right"
        @click="right"
      >
        {{ tx('I know that {0} is right for this beer', [gravity]) }}
      </Button>
    </div>
    <p v-if="state.right_fg !== null" class="flex flex-wrap items-center gap-x-2 text-muted-foreground" data-testid="fg-said-right">
      <Icon name="mdi:check" class="h-4 w-4 shrink-0" />
      <span>{{ tx('You said that {0} is the right final gravity for this beer.', [state.right_fg.toFixed(3)]) }}</span>
      <Button v-if="!readOnly" type="button" variant="link" class="h-auto p-0" :disabled="saving" data-testid="fg-take-back" @click="back">
        {{ tx('Take that back') }}
      </Button>
    </p>
  </div>
</template>
