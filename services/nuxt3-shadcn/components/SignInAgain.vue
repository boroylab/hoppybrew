<script setup lang="ts">
/** The password, asked on top of the page: see `lib/signInAgain.ts`. */
import { ref, watch } from 'vue'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { useAuth } from '@/composables/useAuth'
import { markSignedOut, useCurrentUser } from '@/composables/useCurrentUser'
import { errorMessage } from '@/lib/errors'
import { askingToSignIn, signedInAgain, stayWithoutSigningIn } from '@/lib/signInAgain'
import { tx } from '@/lib/translate'

const { login } = useAuth()
const { user } = useCurrentUser()
const route = useRoute()

const password = ref('')
const error = ref('')
const busy = ref(false)
// Kept for the words on it while the page changes hands.
const name = ref('')

watch(askingToSignIn, (asking) => {
  password.value = ''
  error.value = ''
  if (asking) name.value = user.value?.username ?? ''
})

async function submit() {
  error.value = ''
  busy.value = true
  try {
    await login(name.value, password.value)
    signedInAgain()
  } catch (e) {
    error.value = errorMessage(e, tx('Login failed'))
  } finally {
    busy.value = false
  }
}

async function signInAsSomebodyElse() {
  const back = route.fullPath
  signedInAgain()
  markSignedOut()
  await navigateTo(`/login?redirect=${encodeURIComponent(back)}`)
}

const onOpenChange = (open: boolean) => {
  if (!open) stayWithoutSigningIn(route.path)
}
</script>

<template>
  <AlertDialog :open="askingToSignIn" @update:open="onOpenChange">
    <AlertDialogContent on-top nothing-to-save data-testid="sign-in-again">
      <AlertDialogHeader>
        <AlertDialogTitle>Sign in again</AlertDialogTitle>
        <AlertDialogDescription>
          You were signed out. What you typed is still on this page, but it is not saved yet: sign in, then save it again.
        </AlertDialogDescription>
      </AlertDialogHeader>
      <form class="space-y-4" @submit.prevent="submit">
        <!-- For the password manager, which wants to know whose password it is. -->
        <input type="text" :value="name" autocomplete="username" class="hidden" readonly aria-hidden="true" tabindex="-1" />
        <div class="space-y-2">
          <Label for="sign-in-again-password">{{ tx('Password for {0}', [name]) }}</Label>
          <input
            id="sign-in-again-password"
            v-model="password"
            type="password"
            autocomplete="current-password"
            required
            class="h-11 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
        <p v-if="error" role="alert" class="text-sm text-destructive">{{ error }}</p>
        <div class="flex flex-col gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="ghost" class="h-11 sm:h-10" @click="signInAsSomebodyElse">Sign in as somebody else</Button>
          <Button type="button" variant="outline" class="h-11 sm:h-10" @click="onOpenChange(false)">Not now</Button>
          <Button type="submit" class="h-11 sm:h-10" :disabled="busy">{{ busy ? 'Signing in…' : 'Sign in' }}</Button>
        </div>
      </form>
    </AlertDialogContent>
  </AlertDialog>
</template>
