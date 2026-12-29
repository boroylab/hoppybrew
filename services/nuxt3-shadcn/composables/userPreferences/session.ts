/**
 * The preferences the app shares, and whose they are: loading them for the
 * signed-in account, saving a change, and dropping them on sign-out (#660).
 * Moved out of `useUserPreferences.ts` (#66), which still exports every
 * name it did.
 */
import type { Ref } from 'vue'
import type { ToastApi } from '@/composables/useToast'
import type { CurrentUser } from '@/composables/useCurrentUser'
import { DEFAULT_PREFERENCES, type UserPreferences } from './options'
import {
  LEGACY_OWN_CHOICES_KEY,
  LEGACY_STORAGE_KEY,
  STORAGE_KEY,
  accountOf,
  cachedPreferencesFor,
  fetchInstallPreferences,
  keepsPreferencesLocal,
  mergedPreferences,
  ownChoicesFor,
  persistPreferences,
  writeAccountCopy,
  type PersistResult,
  type PreferencesAccount,
} from './storage'
import { changedElsewhere } from '@/lib/changes'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// Whose preferences the shared state holds (#660)
// ---------------------------------------------------------------------------

/** The shared state the functions below read and write. */
export interface PreferencesState {
  preferences: Ref<UserPreferences>
  /** The install's preferences as the server last confirmed them. */
  install: Ref<Partial<UserPreferences>>
}

// The account the state was loaded for, `undefined` until it is: shared by
// every useUserPreferences() call, like the state itself. It replaces a
// once-per-page-load flag that signing out never cleared, so the next person
// to sign in kept the last one's preferences (#660).
let syncedFor: PreferencesAccount | undefined
// Bumped by every reset and load, and by every save, so an answer that
// arrives after the account changed, or after a newer save, is not applied.
let syncRun = 0
let saveRun = 0
// The load on its way.
let loading: Promise<void> | null = null
// One save at a time, in the order they were made (#186).
let saves: Promise<unknown> = Promise.resolve()
// What each of them changes, until it is answered: stays on the screen over
// whatever the server says meanwhile (#187).
let waiting: Partial<UserPreferences>[] = []
// The screen as it was last filled or saved. What differs from it now is what
// the brewer has just changed (#284).
let seen: UserPreferences = { ...DEFAULT_PREFERENCES }
let localOnly = false

const changedSince = (base: UserPreferences, now: UserPreferences): Partial<UserPreferences> =>
  Object.fromEntries(
    Object.entries(now).filter(([key, value]) => value !== base[key as keyof UserPreferences])
  )

/** Put on the screen what the server has, under what was changed here and is not there yet. */
const show = (state: PreferencesState, account: PreferencesAccount): void => {
  const typed = changedSince(seen, state.preferences.value)
  seen = {
    ...mergedPreferences(
      cachedPreferencesFor(account),
      state.install.value,
      localOnly ? ownChoicesFor(account) : {}
    ),
    ...(Object.assign({}, ...waiting) as Partial<UserPreferences>),
  }
  const now = { ...seen, ...typed }
  // The whole app reads these: only when there is something new.
  if (Object.keys(changedSince(state.preferences.value, now)).length) state.preferences.value = now
}

/** The account the shared state was loaded for, `undefined` until it is. */
export const preferencesLoadedFor = (): PreferencesAccount | undefined => syncedFor

/** Drop the loaded preferences: on sign-out, and before loading someone else's. */
export const resetPreferencesState = (state: PreferencesState): void => {
  syncedFor = undefined
  syncRun++
  saveRun++
  loading = null
  // A save that never answers does not hold up the next account's.
  saves = Promise.resolve()
  waiting = []
  seen = { ...DEFAULT_PREFERENCES }
  state.preferences.value = { ...DEFAULT_PREFERENCES }
  state.install.value = {}
}

/** Take in what the server has. Offline: this account's local copy stays. */
const readInstall = async (state: PreferencesState, account: PreferencesAccount, url: string): Promise<void> => {
  const run = syncRun
  const save = saveRun
  try {
    const server = (await fetchInstallPreferences(url)) || {}
    // A save made while it was out is newer, and its own answer says more.
    if (run !== syncRun || (save !== saveRun && loading === null)) return
    state.install.value = server
    writeAccountCopy(
      STORAGE_KEY,
      account,
      mergedPreferences(cachedPreferencesFor(account), server, localOnly ? ownChoicesFor(account) : {})
    )
    show(state, account)
  } catch (e) {
    console.warn('Could not sync preferences from server; using local copy.', e)
  }
}

/**
 * Load `current`'s preferences: this browser's copy of theirs at once, then
 * the install's from the server. Does nothing if they are already loaded;
 * someone else's are dropped first.
 */
export const syncPreferences = async (
  state: PreferencesState,
  current: Pick<CurrentUser, 'id' | 'role'> | null,
  url: string
): Promise<void> => {
  const account = accountOf(current)
  if (syncedFor === account) return
  if (syncedFor !== undefined) resetPreferencesState(state)
  syncedFor = account
  syncRun++
  localOnly = keepsPreferencesLocal(current)
  // The copies kept before #660 say nobody's name: never seed anyone from them.
  try {
    localStorage.removeItem(LEGACY_STORAGE_KEY)
    localStorage.removeItem(LEGACY_OWN_CHOICES_KEY)
  } catch { /* storage unavailable */ }
  // Whatever was painted before it was known whose they are.
  seen = { ...state.preferences.value }
  show(state, account)
  const started = readInstall(state, account, url)
  loading = started
  await started
  if (loading === started) loading = null
}

/**
 * Look again what the server has, for a page that was left open while somebody
 * changed a setting on another device (#284).
 */
export const refreshPreferences = async (state: PreferencesState, url: string): Promise<void> => {
  if (syncedFor === undefined || loading || waiting.length) return
  await readInstall(state, syncedFor, url)
}

/**
 * Keep what was changed on the screen (`snapshot`) for `current`. A writer's
 * refused or failed save puts the screen back on what the server has (the next
 * page load would show the same) and says so; a viewer's never leaves the
 * browser. Nothing is kept or sent unless the state was loaded for `current`,
 * so units loaded for someone else can never be saved as theirs.
 *
 * Only the changed settings are sent (#284). One that was changed on another
 * device meanwhile keeps that value, which is shown, with a word about it.
 *
 * It waits for the save before it, and for a load on its way.
 */
export const savePreferencesFor = async (
  state: PreferencesState,
  snapshot: UserPreferences,
  current: Pick<CurrentUser, 'id' | 'role'> | null,
  { url, toast }: { url: string; toast: Pick<ToastApi, 'error' | 'warning'> }
): Promise<PersistResult | null> => {
  const account = accountOf(current)
  if (syncedFor !== account) {
    console.warn('Preferences not saved: they were not loaded for this account.')
    return null
  }
  const changes = changedSince(seen, snapshot)
  if (!Object.keys(changes).length) return null
  seen = { ...snapshot }
  waiting.push(changes)
  saveRun++
  const before = saves
  const load = loading
  const save = async () => {
    await before
    await load
    // Signed out, or somebody else signed in, while it waited.
    if (syncedFor !== account) return null
    return await persistPreferences(changes, { url, localOnly, install: state.install.value, account })
  }
  const saving = save()
  saves = saving.catch(() => undefined)
  const result = await saving
  // A sign-out or another account has taken over the screen.
  if (!result || syncedFor !== account) return result
  waiting = waiting.filter((one) => one !== changes)
  if (result.where === 'server') state.install.value = result.install
  // The next save takes along what this one could not.
  if (result.where === 'failed' && waiting[0]) Object.assign(waiting[0], { ...changes, ...waiting[0] })
  show(state, account)

  if (result.where === 'failed') {
    toast.error(tx('{0} The saved units are shown again.', [result.message]), {
      title: tx('Preferences not saved'),
    })
  } else if (result.where === 'server' && changedElsewhere(changes, result.install).length) {
    toast.warning(tx('The newer choice is shown now. Choose again if yours is right.'), {
      title: tx('Changed on another device too'),
    })
  }
  return result
}

/**
 * Who is signed in changed (`useCurrentUser`): a sign-out (identity cleared)
 * drops the loaded preferences, and a different account gets its own.
 */
export const onIdentityChange = (
  state: PreferencesState,
  user: Pick<CurrentUser, 'id'> | null,
  loaded: boolean,
  reload: () => void
): void => {
  if (!loaded) {
    if (user === null && syncedFor !== undefined) resetPreferencesState(state)
    return
  }
  if (accountOf(user) !== syncedFor) reload()
}
