/**
 * The figures typed on brew day that are not saved yet (#306).
 *
 * Every figure has its own Save, and "Start Fermentation" used to go on
 * without what stood in the boxes. A box tells of itself here
 * (`useTypedFigure`); the button that ends the step saves them all first.
 */
import { onScopeDispose } from 'vue'
import { askFirst } from '@/lib/askFirst'
import { tx } from '@/lib/translate'
import { askBeforeLeaving } from '@/lib/unsavedForms'

export interface TypedFigure {
  batchId: () => number | string | null | undefined
  name: () => string
  /** Typed, and neither saved nor kept on this device. */
  unsaved: () => boolean
  /** Saves it if that is needed. Why it could not be, or null. */
  save: () => Promise<string | null>
  /** Back to what is recorded. */
  drop: () => void
}

const figures = new Set<TypedFigure>()

/** Called in `setup`; ends with the box. Leaving the page asks. */
export function useTypedFigure(figure: TypedFigure): void {
  figures.add(figure)
  onScopeDispose(() => figures.delete(figure))
  askBeforeLeaving(figure.unsaved)
}

/** Save what is typed for a batch. A figure that cannot be saved asks; false: stay here. */
export async function saveTypedFigures(batchId: number | string | null | undefined): Promise<boolean> {
  const left: Array<{ figure: TypedFigure; problem: string }> = []
  for (const figure of figures) {
    if (String(figure.batchId()) !== String(batchId)) continue
    const problem = await figure.save()
    if (problem) left.push({ figure, problem })
  }
  if (!left.length) return true
  const sure = await askFirst({
    title: tx('Go on without this figure?'),
    description: left.map(({ figure, problem }) => `${figure.name()}: ${problem}`).join(' '),
    confirmLabel: tx('Go on without it'),
    cancelLabel: tx('Correct it'),
  })
  if (sure) left.forEach(({ figure }) => figure.drop())
  return sure
}
