/**
 * A new recipe that is not saved yet, kept on this device (#324).
 *
 * A phone closes an app in the background when it needs the memory, and what
 * was typed went with it. Only for a recipe that does not exist yet: a kept
 * edit could write old figures over a recipe that was changed since
 * (`unsavedForms.ts`). Leaving the page, saved or not, removes the draft, so
 * one is only found after the app was closed. It is its owner's alone.
 */
const KEY = 'hoppybrew.new-recipe.draft.v1'

export interface NewRecipeDraft {
  boxes: Record<string, string | number>
  styleId: string
  beverageType: string
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === 'object' && !Array.isArray(value)

export function keepNewRecipe(owner: number | undefined, draft: NewRecipeDraft): void {
  if (owner === undefined) return
  try {
    localStorage.setItem(KEY, JSON.stringify({ owner, ...draft }))
  } catch {
    // Switched off or full: then there is no draft, as before.
  }
}

export function dropNewRecipe(): void {
  try {
    localStorage.removeItem(KEY)
  } catch {
    // Nothing was kept either.
  }
}

/** The draft of this account, or null. Never throws: anything can be in the storage. */
export function keptNewRecipe(owner: number | undefined): NewRecipeDraft | null {
  if (owner === undefined) return null
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(KEY) ?? 'null')
    if (!isRecord(stored) || stored.owner !== owner || !isRecord(stored.boxes)) return null
    return {
      boxes: Object.fromEntries(
        Object.entries(stored.boxes).filter(
          (box): box is [string, string | number] => typeof box[1] === 'string' || typeof box[1] === 'number'
        )
      ),
      styleId: typeof stored.styleId === 'string' ? stored.styleId : '',
      beverageType: typeof stored.beverageType === 'string' ? stored.beverageType : '',
    }
  } catch {
    return null
  }
}
