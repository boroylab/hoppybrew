/**
 * "Are you sure?" from anywhere: a composable or a page asks, the one dialog
 * in app.vue shows it. The browser's own `confirm()` stays English, says "OK"
 * and can be switched off for the whole site.
 *
 *   if (!(await askFirst({ title: tx('Delete this step?'), confirmLabel: tx('Delete step') }))) return
 *
 * Say what happens, and let the button name it.
 */
import type { ConfirmRequest } from '@/components/ConfirmDialog.vue'
import { tx } from '@/lib/translate'

type Answer = (question: ConfirmRequest) => boolean | Promise<boolean>

let answer: Answer | null = null

/** Who shows the questions. Returns how to stop. */
export function answerQuestions(by: Answer): () => void {
  answer = by
  return () => {
    if (answer === by) answer = null
  }
}

/** Nobody there to ask is a no. */
export const askFirst = async (question: ConfirmRequest): Promise<boolean> =>
  (await answer?.({ cancelLabel: tx('Keep it'), ...question })) ?? false
