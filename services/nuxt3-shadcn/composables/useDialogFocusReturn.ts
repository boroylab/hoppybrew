/**
 * Focus goes back to whatever opened a dialog when it closes (#644).
 *
 * radix-vue returns focus on close only to a `DialogTrigger`. A dialog opened
 * from code -- several buttons open the same step editor, and the mash
 * template picker is mounted by its page -- has none, and radix then sends
 * focus nowhere: a keyboard user is dropped at the top of the page.
 *
 * The shared `DialogContent` and `AlertDialogContent` do this for every dialog.
 * One opened from a three-dots menu gives focus back to the dots: the entry
 * that was pressed is gone with its menu.
 *
 * Elsewhere, call `rememberOpener()` as the dialog opens (while the opening button still
 * has focus) and pass `returnFocus` to `DialogContent`'s `@close-auto-focus`.
 * If the opener has gone from the page meanwhile, focus is left to the
 * browser, as before.
 */
export function useDialogFocusReturn() {
  let opener: HTMLElement | null = null

  const rememberOpener = () => {
    const active = document.activeElement
    const menu = active?.closest('[role="menu"]')
    const from = menu
      ? document.getElementById(menu.getAttribute('aria-labelledby') ?? '')
      : active
    opener = from instanceof HTMLElement && from !== document.body ? from : null
  }

  const returnFocus = (event: Event) => {
    const target = opener
    opener = null
    if (event.defaultPrevented || !target?.isConnected) return
    event.preventDefault()
    target.focus()
  }

  return { rememberOpener, returnFocus }
}
