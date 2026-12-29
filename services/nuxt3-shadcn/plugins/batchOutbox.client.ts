/**
 * Sends what was entered on a brew day and is not saved yet (#211), on
 * whatever page the app is: when it is known who is signed in, and when the
 * connection comes back. See `composables/useBatchOutbox.ts`.
 */
import { watch } from 'vue'
import { useBatchOutbox } from '~/composables/useBatchOutbox'
import { useCurrentUser } from '~/composables/useCurrentUser'
import { whenConnected } from '~/lib/whenConnected'

export default defineNuxtPlugin(() => {
  const { user, loaded, session } = useCurrentUser()
  const { sendAll } = useBatchOutbox()
  const send = (afresh = false) => {
    if (loaded.value && session.value !== 'signed-out') sendAll(afresh)
  }
  watch([user, loaded], () => send(), { immediate: true })
  whenConnected(send)
})
