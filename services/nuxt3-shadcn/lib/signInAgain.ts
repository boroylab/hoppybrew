/**
 * Signed out while something is on the page: the sign-in ran out, or was ended
 * on another device. Going to the sign-in page would lose what was typed, so
 * `SignInAgain` in app.vue asks for the password on top of the page.
 */
import { ref } from 'vue'

export const askingToSignIn = ref(false)
/** The page somebody chose to stay on, signed out: to copy their text, say. */
let stayedOn: string | null = null

export function askToSignIn(): void {
  askingToSignIn.value = true
}

export function stayWithoutSigningIn(path: string): void {
  stayedOn = path
  askingToSignIn.value = false
}

export function signedInAgain(): void {
  stayedOn = null
  askingToSignIn.value = false
}

/** Must this page stay where it is, although nobody is signed in? */
export const staysOn = (path: string): boolean => askingToSignIn.value || stayedOn === path
