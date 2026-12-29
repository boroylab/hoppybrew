<script setup lang="ts">
/**
 * The "Edit Equipment Profile" dialog. Extracted from
 * pages/profiles/equipment/index.vue (#66); `profile` is the page's copy of
 * the row, so the inputs write straight into it.
 */
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import EquipmentProfileFields from '@/components/profiles/equipment/EquipmentProfileFields.vue'
import type { EquipmentProfileRow } from '@/composables/equipmentProfilePage'

const open = defineModel<boolean>('open', { default: false })
// `error`: why the last save was refused, shown here rather than in the
// list's place (#626).
defineProps<{ profile: EquipmentProfileRow | null; error?: string | null }>()
const emit = defineEmits<{ save: [] }>()
</script>

<template>
  <Dialog v-model:open="open">
    <!-- As wide as New Profile, and for its reason: see there. -->
    <DialogContent class="sm:max-w-[min(56rem,calc(100vw-2rem))] max-h-[90vh] overflow-y-auto">
      <DialogHeader>
        <DialogTitle>Edit Equipment Profile</DialogTitle>
        <DialogDescription
          >Update your equipment configuration</DialogDescription
        >
      </DialogHeader>

      <EquipmentProfileFields v-if="profile" :form="profile" id-prefix="edit" />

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
        <Button @click="emit('save')"> Update Profile </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
