/**
 * Finds the forms of the app by pressing its buttons, and fills them in.
 * Nothing here knows a form (see `wholeApp.ts` for the app and the server).
 */
import { __resetBatchOutbox } from '@/composables/useBatchOutbox'
import { useToast } from '@/composables/useToast'
import { specGlobals } from './specGlobals'
import { breweryServer, openApp, settled } from './wholeApp'

export interface Form {
  /** The page, `/batches/3`. */
  page: string
  /** What to press there to see the form; nothing when it is the page itself. */
  press: string[]
}

type Box = HTMLInputElement | HTMLTextAreaElement
const NOT_TYPED = /^(button|checkbox|file|radio|range|search|submit|hidden)$/

export const words = (el: Element) =>
  (el.getAttribute('aria-label') ?? el.textContent ?? '').replace(/\s+/g, ' ').trim()
/** A button with only an icon is named by that. */
const nameOf = (el: Element) =>
  words(el) || (el.getAttribute('title') ?? el.querySelector('[data-icon]')?.getAttribute('data-icon') ?? '')
/** "Delete: Saaz" and "Delete: Citra" are the same button on two rows. */
const kind = (el: Element) =>
  (el.getAttribute('data-testid') || nameOf(el).replace(/[:“"].*$|\[Demo\].*$/, '')).replace(/\d+([.,]\d+)?/g, '').trim()

export const dialogs = () => [...document.querySelectorAll<HTMLElement>('[role="dialog"], [role="alertdialog"]')]
export const place = () => dialogs().at(-1) ?? document.body
const buttonsIn = (el: Element) =>
  [...el.querySelectorAll<HTMLButtonElement>('button')].filter((b) => !b.disabled && b.getAttribute('role') !== 'combobox')
export const boxesIn = (el: Element) =>
  [...el.querySelectorAll<Box>('input, textarea')].filter(
    (box) => !NOT_TYPED.test(box.type) && !box.disabled && !box.readOnly && box.getAttribute('aria-hidden') !== 'true' && !/^(search|filter)/i.test(labelOf(box))
  )

const key = (el: Element, name: string) =>
  el.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true, cancelable: true }))

export async function press(el: HTMLElement): Promise<void> {
  if (el.getAttribute('aria-haspopup') === 'menu') key(el, 'Enter')
  else el.click()
  await settled()
}

const menu = () => [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')]

export class Visit {
  server = breweryServer()
  wrapper!: Awaited<ReturnType<typeof openApp>>['wrapper']
  router!: Awaited<ReturnType<typeof openApp>>['router']

  static async to(form: Form, server: Partial<ReturnType<typeof breweryServer>> = {}): Promise<Visit> {
    const visit = new Visit()
    Object.assign(visit.server, server)
    Object.assign(visit, await openApp(form.page, visit.server))
    // A page that starts with a question ("which template?"): none.
    if (dialogs().length && !boxesIn(place()).length) await sayNo()
    for (const what of form.press) await visit.pressOne(what)
    return visit
  }

  async pressOne(what: string): Promise<void> {
    const found = [...menu(), ...buttonsIn(document.body)].find((el) => kind(el) === what)
    if (!found) throw new Error(`there is no "${what}" on ${this.router.currentRoute.value.path}`)
    await press(found)
  }

  /** What was sent since the last time this was asked. */
  sent() {
    return this.server.writes.splice(0)
  }

  async end(): Promise<void> {
    // The next visit has the same modules, so nothing may still be on its way in them.
    this.server.release()
    await settled()
    __resetBatchOutbox()
    useToast().clear()
    specGlobals.clearNuxtState?.()
    this.wrapper.unmount()
    document.body.innerHTML = ''
    localStorage.clear()
    sessionStorage.clear()
  }
}

/** Every form of a page: its own boxes, and those behind each of its buttons. */
export async function formsOf(page: string): Promise<Form[]> {
  const forms: Form[] = []
  let visit = await Visit.to({ page, press: [] })
  const here = () => `${visit.router.currentRoute.value.path} ${boxesIn(document.body).length} ${dialogs().length}`
  const anew = async () => {
    await visit.end()
    visit = await Visit.to({ page, press: [] })
  }
  if (boxesIn(document.body).length) forms.push({ page, press: [] })
  const tried = new Set<string>()
  const look = async (path: string[]) => {
    const before = here()
    const writes = visit.server.writes.length
    await visit.pressOne(path.at(-1)!)
    if (menu().length && path.length === 1) {
      for (const item of [...new Set(menu().map(kind))]) {
        await anew()
        await visit.pressOne(path[0]!)
        await look([path[0]!, item])
      }
      return anew()
    }
    if (here() === before && visit.server.writes.length === writes) return
    const moved = visit.router.currentRoute.value.path !== page
    if (!moved && boxesIn(place()).length && here() !== before) forms.push({ page, press: path })
    await anew()
  }
  for (;;) {
    const next = [...buttonsIn(document.body)].map(kind).find((what) => what && !tried.has(what))
    if (!next) break
    tried.add(next)
    await look([next])
  }
  await visit.end()
  return forms
}

export interface Typed {
  box: string
  value: string
  /** As it was typed; a box may follow another one that is typed after it. */
  first?: string
}

const labelOf = (box: Element): string => {
  const label = box.id ? document.querySelector(`label[for=${JSON.stringify(box.id)}]`) : box.closest('label')
  return (box.getAttribute('aria-label') || label?.textContent || box.getAttribute('placeholder') || box.id).trim()
}

/** Something for this box that no other box gets, as a brewer types it. */
function somethingFor(box: Box, n: number): string {
  const about = `${labelOf(box)} ${box.id} ${box.getAttribute('placeholder') ?? ''}`
  // The days the clocks change, and half past midnight: another day in UTC.
  if (box.type === 'date') return n % 2 ? '2026-03-29' : '2026-10-25'
  if (box.type === 'datetime-local') return n % 2 ? '2026-03-29T00:30' : '2026-10-25T00:30'
  if (box.type === 'time') return `00:${10 + n}`
  if (box.type === 'password') return /current/i.test(about) ? 'the password so far' : 'a long enough password'
  if (box.type === 'email') return `box${n}@example.org`
  if (box.type === 'url' || /https?:|\burl\b/i.test(about)) return `https://shop.example/${n}`
  if (box.getAttribute('role') === 'spinbutton' || /decimal|numeric/.test(box.inputMode)) {
    if (/gravity|\b[OF]G\b|_og|_fg|1\.0\d\d/i.test(about)) return `1,0${10 + n}`
    if ((box.getAttribute('step') === '1' || box.inputMode === 'numeric')) return String(Math.max(Number(box.getAttribute('aria-valuemin') ?? 0), 10 + n))
    const most = Number(box.getAttribute('aria-valuemax') ?? (box.getAttribute('max') || 1e9))
    const least = Number(box.getAttribute('aria-valuemin') ?? (box.getAttribute('min') || 0))
    const figure = Math.max(10 + n, least + 1)
    return `${figure >= most ? Math.floor((least + most) / 2) : figure},3`
  }
  return `Typed ${n} here`
}

const sayNo = async () => {
  const no = buttonsIn(place()).find((b) => NOT_SAVING.test(words(b)))
  if (no) await press(no)
}

/** Type into every box, and choose something where nothing is chosen. */
export async function fillIn(): Promise<Typed[]> {
  const done = new Set<Element>()
  const open = dialogs().length
  for (let turn = 0; turn < 12; turn++) {
    const select = [...place().querySelectorAll<HTMLElement>('[role="combobox"][data-placeholder]')].find((el) => !done.has(el))
    if (!select) break
    done.add(select)
    key(select, 'Enter')
    await settled(1)
    const options = [...document.querySelectorAll('[role="option"]')]
    options.at(-1)?.dispatchEvent(new Event('pointerup', { bubbles: true }))
    if (!options.length) key(select, 'Escape')
    await settled(1)
    // Some choices ask "are you sure?" first: no.
    if (dialogs().length > open) await sayNo()
  }
  for (const select of place().querySelectorAll('select')) {
    if (select.value || select.disabled) continue
    select.value = [...select.options].at(-1)!.value
    select.dispatchEvent(new Event('change', { bubbles: true }))
    await settled(1)
  }
  const first = new Map<Element, string>()
  for (let n = 1; n < 80; n++) {
    const box = boxesIn(place()).find((el) => !done.has(el))
    if (!box) break
    done.add(box)
    first.set(box, somethingFor(box, n))
    await typeInto(box, first.get(box)!)
  }
  return boxesIn(place()).map((box, n) => ({ ...typedNow()[n]!, first: first.get(box) }))
}

export async function typeInto(box: Box, value: string): Promise<void> {
  box.focus()
  box.value = value
  box.dispatchEvent(new Event('input', { bubbles: true }))
  box.dispatchEvent(new Event('change', { bubbles: true }))
  await settled(1)
  box.blur()
  await settled(1)
}

export const typedNow = (): Typed[] => boxesIn(place()).map((box) => ({ box: labelOf(box), value: box.value }))

const NOT_SAVING = /^(cancel|close|back|delete|remove|✕|discard|sign out)/i

/** The buttons that may send the form: those that say so, then from the last one, where Save stands. */
export function likelySaves(all = true): string[] {
  const buttons = buttonsIn(place()).filter((b) => !NOT_SAVING.test(words(b)))
  const says = (b: HTMLElement) => SAVING.test(words(b))
  const sure = [...buttons.filter(says), ...buttons.filter((b) => b.type === 'submit' && b.closest('form'))]
  return [...new Set((all ? [...sure, ...buttons.reverse()] : sure).map(kind))]
}

const SAVING = /^(save|create|update|change password)\b/i
/** Save this box: with Enter, or with the nearest button that says so. */
export async function pressNear(box: Element, saved: () => boolean): Promise<void> {
  key(box, 'Enter')
  await settled()
  if (saved()) return
  for (const says of [SAVING, /^(add|set|receive|mark|upload)\b/i]) {
    for (let around = box.parentElement; around && around !== document.body; around = around.parentElement) {
      const button = buttonsIn(around).filter((b) => says.test(words(b))).at(-1)
      if (button) return press(button)
    }
  }
}

/** The button that sends the form. */
export async function findSave(visit: Visit): Promise<string | null> {
  visit.sent()
  visit.server.how = 'refuses'
  for (const what of likelySaves()) {
    await pressSave(what)
    if (visit.server.writes.length) return what
  }
  return null
}

export const buttonNamed = (what: string) => buttonsIn(place()).find((b) => kind(b) === what)

/** Press it, and say yes when it asks ("Is the date right?"). */
export async function pressSave(what: string): Promise<void> {
  const before = dialogs().length
  const button = buttonNamed(what)
  if (!button) return
  const said = words(button)
  await press(button)
  // It may ask in the form itself: "Save" is "Save with this date" then.
  const now = buttonNamed(what)
  if (now && words(now).startsWith(`${said} `)) return press(now)
  if (dialogs().length <= before || boxesIn(place()).length) return
  const yes = buttonsIn(place()).filter((b) => !NOT_SAVING.test(words(b))).at(-1)
  if (yes) await press(yes)
}
