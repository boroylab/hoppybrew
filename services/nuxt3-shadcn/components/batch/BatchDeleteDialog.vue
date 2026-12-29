<script setup lang="ts">
/**
 * "Delete Batch": the question, and the delete (#497, #238). Mounted while it
 * asks (`v-if`), by the batch page and the batch list.
 *
 * Ingredients taken from stock for the batch are listed, and there are two
 * buttons that say what happens to them. After the delete nothing is left to
 * put them back from. The likelier of the two is the first, solid one.
 */
import { computed, onMounted, ref } from 'vue'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { batchDeleteQuestion, suggestsPuttingBack, takenFromStock } from '@/composables/batchDelete'
import { takenText } from '@/composables/batchStockList'
import type { BatchStockLine } from '@/composables/inventoryLedger/types'
import { useBatches, type Batch } from '@/composables/useBatches'
import { useInventoryLedger } from '@/composables/useInventoryLedger'
import { useToast } from '@/composables/useToast'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

const props = defineProps<{ batch: Batch }>()
const emit = defineEmits<{ close: []; deleted: [] }>()

const { remove, error } = useBatches()
const ledger = useInventoryLedger()
const toast = useToast()

const taken = ref<BatchStockLine[]>([])
const reading = ref(true)
const unread = ref(false)
const busy = ref(false)

const question = computed(() => batchDeleteQuestion(props.batch))
const putBackFirst = computed(() => suggestsPuttingBack(props.batch))

onMounted(async () => {
  try {
    taken.value = takenFromStock(await ledger.fetchBatchStock(props.batch.id))
  } catch {
    unread.value = true
  } finally {
    reading.value = false
  }
})

async function deleteBatch(putBack: boolean) {
  if (busy.value) return
  busy.value = true
  const { success } = await remove(props.batch.id, putBack)
  busy.value = false
  if (!success) {
    // `useApi` has said why in a toast. The shared `error` would replace the
    // page with an error card, and the batch is still there.
    error.value = null
    emit('close')
    return
  }
  if (putBack) toast.success(tx('{0} put back into stock.', [plural(taken.value.length, 'ingredient')]))
  emit('deleted')
}
</script>

<template>
  <AlertDialog :open="true" @update:open="(open: boolean) => { if (!open && !busy) emit('close') }">
    <AlertDialogContent class="grid-cols-1" data-testid="batch-delete-dialog">
      <AlertDialogHeader>
        <AlertDialogTitle class="break-words">{{ question.title }}</AlertDialogTitle>
        <AlertDialogDescription>{{ question.description }}</AlertDialogDescription>
      </AlertDialogHeader>

      <section v-if="taken.length" class="min-w-0 space-y-2 text-sm" data-testid="batch-delete-stock">
        <h3 class="font-medium">Taken from your stock for this batch</h3>
        <ul class="max-h-48 divide-y overflow-y-auto rounded-md border px-3">
          <li v-for="line in taken" :key="`${line.inventory_item_type}:${line.inventory_item_id}`" class="py-1.5">
            <span class="block break-words">{{ line.name }}</span>
            <span class="block break-words text-xs text-muted-foreground">{{ takenText(line) }}</span>
          </li>
        </ul>
        <p class="text-muted-foreground">
          {{ putBackFirst ? 'It was not brewed, so you probably still have them.' : 'It was brewed, so they are probably used up.' }}
        </p>
      </section>
      <p v-else-if="unread" class="text-sm text-muted-foreground" data-testid="batch-delete-unread">
        Your stock could not be read. What was taken from it for this batch stays used.
      </p>

      <!-- Long names under each other, the suggested one on top. -->
      <AlertDialogFooter v-if="taken.length" class="gap-2 sm:flex-col-reverse">
        <AlertDialogCancel class="mt-0" :disabled="busy">Cancel</AlertDialogCancel>
        <Button
          :class="putBackFirst ? 'order-1' : 'order-2'"
          :variant="putBackFirst ? 'outline' : 'destructive'"
          :disabled="busy"
          data-testid="batch-delete-leave"
          @click="deleteBatch(false)"
        >
          Delete and leave them used
        </Button>
        <Button
          :class="putBackFirst ? 'order-2' : 'order-1'"
          :variant="putBackFirst ? 'destructive' : 'outline'"
          :disabled="busy"
          data-testid="batch-delete-put-back"
          @click="deleteBatch(true)"
        >
          Delete and put them back
        </Button>
      </AlertDialogFooter>
      <AlertDialogFooter v-else>
        <AlertDialogCancel :disabled="busy">Cancel</AlertDialogCancel>
        <Button variant="destructive" :disabled="reading || busy" data-testid="batch-delete-confirm" @click="deleteBatch(false)">
          Delete Batch
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>
