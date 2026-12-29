<script setup lang="ts">
/**
 * "New Profile" and its "Create Equipment Profile" dialog. Extracted from
 * pages/profiles/equipment/index.vue (#66); the form object is the page's,
 * so the inputs write straight into it.
 */
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import EquipmentProfileFields from '@/components/profiles/equipment/EquipmentProfileFields.vue'
import type { EquipmentProfileRow } from '@/composables/equipmentProfilePage'

const open = defineModel<boolean>('open', { default: false })
// `error`: why the last create was refused, shown here rather than in the
// list's place (#626).
defineProps<{
  form: Partial<EquipmentProfileRow>
  error?: string | null
}>()
const emit = defineEmits<{ create: [] }>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogTrigger as-child>
      <Button class="flex items-center gap-2">
        <Icon name="lucide:plus" class="h-4 w-4" />
        New Profile
      </Button>
    </DialogTrigger>
    <!-- `sm:max-w-…`, not a bare `max-w-4xl`: the shared dialog's own
         `max-w-lg` comes later in the stylesheet than `max-w-2xl` and
         wider, so the bare class had no effect and this form's three- and
         four-column rows were squeezed into 512px. See
         test/components/DialogDesktopWidth.spec.ts. -->
    <DialogContent class="sm:max-w-[min(56rem,calc(100vw-2rem))] max-h-[90vh] overflow-y-auto">
      <DialogHeader>
        <DialogTitle>Create Equipment Profile</DialogTitle>
        <DialogDescription>
          Set up a new brewing equipment configuration
        </DialogDescription>
      </DialogHeader>

      <EquipmentProfileFields :form="form" id-prefix="new" />

      <p
        v-if="error"
        role="alert"
        data-testid="dialog-error"
        class="text-sm text-destructive"
      >
        {{ error }}
      </p>

      <DialogFooter>
        <Button variant="outline" @click="open = false">
          Cancel
        </Button>
        <Button :disabled="!form.name" @click="emit('create')">
          Create Profile
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
