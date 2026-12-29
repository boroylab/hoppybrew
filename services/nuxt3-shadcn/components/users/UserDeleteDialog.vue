<template>
  <!-- Delete. Deactivate is the normal action; this one says what it does. -->
  <AlertDialog :open="!!deleting" @update:open="closeDelete">
    <AlertDialogContent class="sm:max-w-lg">
      <AlertDialogHeader>
        <AlertDialogTitle>Delete {{ deleting?.username }}?</AlertDialogTitle>
        <AlertDialogDescription>
          The account is removed and cannot sign in again. Deleted with it:
          its Tasting Journal with the photos, its AI chats, its notification
          settings and its marks on videos. Recipes, batches and profiles are
          kept, and you choose who gets them. Deactivate only stops somebody
          signing in, and can be undone.
        </AlertDialogDescription>
      </AlertDialogHeader>
      <div v-if="others.length" class="space-y-1">
        <Label for="delete-give-to">Give its recipes, batches and profiles to</Label>
        <Select v-model="giveTo">
          <SelectTrigger id="delete-give-to" class="h-11">
            <SelectValue placeholder="Choose an account" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem v-for="user in others" :key="user.id" :value="String(user.id)">
              {{ user.username }}
            </SelectItem>
          </SelectContent>
        </Select>
        <p class="text-sm text-muted-foreground">Not needed when the account has none.</p>
      </div>
      <Alert v-if="deleteError" variant="destructive">
        <Icon name="lucide:circle-alert" class="h-4 w-4" />
        <AlertTitle>Not deleted</AlertTitle>
        <AlertDescription>{{ deleteError }}</AlertDescription>
      </Alert>
      <AlertDialogFooter>
        <AlertDialogCancel class="h-11 sm:h-10" @click="closeDelete(false)">
          Cancel
        </AlertDialogCancel>
        <Button
          variant="destructive"
          class="h-11 sm:h-10"
          :disabled="saving"
          @click="confirmDelete"
        >
          {{ saving ? 'Deleting...' : 'Delete account' }}
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/** Delete an account on the admin Users page, after saying what it does. */
import { computed, ref, watch } from 'vue'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { mayWriteRole } from '@/composables/useCurrentUser'
import type { ManagedUser } from '@/composables/useUsers'

const props = defineProps<{
  /** The account to delete; the dialog is open while it is set. */
  deleting: ManagedUser | null
  /** Every account; the others can be given what this one owns. */
  users: ManagedUser[]
  deleteError: string | null
  saving: boolean
}>()

const emit = defineEmits<{
  /** The dialog's open state changed; only `false` closes it. */
  close: [open: boolean]
  confirm: [giveTo: number | undefined]
}>()

/** Not somebody who may only look: they could change none of it (#412). */
const others = computed(() => props.users.filter((user) => user.id !== props.deleting?.id && mayWriteRole(user.role)))
const giveTo = ref('')
watch(() => props.deleting?.id, () => { giveTo.value = '' })

const closeDelete = (open: boolean) => emit('close', open)
const confirmDelete = () => emit('confirm', Number(giveTo.value) || undefined)
</script>
