/**
 * What every form of the app has to do with what is typed in it, used by
 * `test/pages/everyForm.spec.ts` and `everyFormOfABatch.spec.ts`.
 *
 * The check finds the forms by itself: it opens every page, presses every button
 * and takes whatever shows boxes to type in. So a new form is checked without a
 * line here. It stands at half past midnight in Berlin, when it is still
 * yesterday in UTC, and types commas.
 *
 * When a form fails here, either it does what the rule says it must not, or it
 * means to: then it goes into `MEANT` with the reason.
 */
import { afterAll, afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { somethingUnsaved } from '@/lib/unsavedForms'
import { atBrewerTime, localDay, restoreClock } from './brewerClock'
import {
  Visit, boxesIn, buttonNamed, dialogs, fillIn, findSave, formsOf, likelySaves, place, pressNear, pressSave, typeInto, typedNow, type Form, type Typed,
} from './everyForm'
import { PAGES, addressesOf, prepared, type Write } from './wholeApp'

const RULES = {
  save: 'nothing is sent when it is saved',
  leave: 'it can be left without a question',
  idle: 'nothing was typed yet, and leaving asks already',
  refused: 'the server refuses it: what was typed is gone, or nothing is said',
  offline: 'there is no connection: what was typed is gone, or nothing is said',
  twice: 'a second press sends it a second time',
  lost: 'something that was typed is not sent',
  others: 'more is sent than was changed, over what somebody else changed',
  unread: 'when the server could not be read, empty boxes are saved over what it has',
  today: 'a day is filled in that is not today here',
}
type Rule = keyof typeof RULES

/** What a form means to do all the same, and why. A name may end with `*`. */
const CALCULATES = 'it works something out and saves nothing'
const OWN = 'one person has it, so nobody else changes it'
const MEANT: Record<string, Partial<Record<Rule, string>>> = {
  '/tools': { leave: CALCULATES, save: CALCULATES },
  '/recipes/:id > CALC': { leave: CALCULATES, save: CALCULATES },
  '/login': { leave: 'nobody is signed in yet' },
  '/welcome': { leave: 'nobody is signed in yet' },
  '/inventory/count': {
    leave: 'a count is kept on the device until it is finished',
    save: 'Review comes first, with a button of its own',
  },
  '/recipes/:id > recipe-actions-menu > share-recipe-action': {
    save: 'it makes a file or a text to paste, once both boxes are ticked',
  },
  '/batches/:id > Calculator': {
    refused: 'a planned choice the server refuses goes back to the saved one, with a message (#352)',
  },
  '/batches/:id > view-readings': { leave: 'a window of time to hide', save: 'Hide is its button' },
  '/batches/:id > open-all-readings': { leave: 'a window of time to hide', save: 'Hide is its button' },
  '/batches/:id > add-reading': { lost: 'a pressure typed in psi is stored in bar' },
  '/batches/:id > edit-tasting': { others: OWN },
  '/references/:id': { others: 'the server replaces a link as a whole' },
  '/settings': {
    others: OWN,
    lost: 'the VAT rate is sent by code that only a browser runs (userPreferencesContract.spec.ts)',
  },
  // Here its Save was pressed first: the size is typed on the page of a version that is saved already.
  '/recipes/:id/make-it-mine > mine-save': { lost: 'a version is saved once; its page is then for looking' },
}
const meant = (name: string, rule: Rule): string | undefined =>
  Object.keys(MEANT).find((one) => MEANT[one]![rule] && (one === name || (one.endsWith('*') && name.startsWith(one.slice(0, -1)))))

const isNumber = (box: Typed) => /^-?\d+([.,]\d+)?$/.test(box.value)
/** "12,50" and "12.5" are the same figure. */
const figures = (typed: Typed[]) => typed.map((box) => (isNumber(box) ? String(Number(box.value.replace(',', '.'))) : box.value))
const notices = () =>
  [...document.querySelectorAll('[role="alert"], [role="status"], .text-destructive')].map((el) => el.textContent).join(' ')

/** What it does when the server refuses, when there is no connection, and when Save is pressed again. */
async function answered(visit: Visit, save: string, typed: Typed[]): Promise<Partial<Record<Rule, string>>> {
  const faults: Partial<Record<Rule, string>> = {}
  const kept = () => JSON.stringify(figures(typedNow())) === JSON.stringify(figures(typed))
  const [first] = visit.sent()
  const asked = `${first!.method} ${first!.path}`
  if (!kept()) faults.refused = 'gone'
  else if (!document.body.textContent!.includes('The server does not take this.')) faults.refused = 'nothing said'
  if (!buttonNamed(save)) return faults

  visit.server.how = 'offline'
  await pressSave(save)
  if (!kept()) faults.offline = 'gone'
  else if (!notices().includes("Can't reach HoppyBrew")) faults.offline = 'nothing said'

  visit.sent()
  visit.server.how = 'silent'
  for (let n = 0; n < 3; n++) {
    await pressSave(save)
  }
  const again = visit.sent().filter((write) => `${write.method} ${write.path}` === asked)
  if (again.length > 1) faults.twice = asked
  return faults
}

async function faultsOf(form: Form): Promise<Partial<Record<Rule, string>>> {
  const faults: Partial<Record<Rule, string>> = {}
  const visit = await Visit.to(form)
  let save: string | null = null
  try {
    const days = boxesIn(place()).filter((box) => box.type.startsWith('date') && box.value).map((box) => box.value)
    const other = days.filter((day) => day.slice(0, 10) === localDay(-1))
    if (other.length) faults.today = other.join()

    // A button on the page may have put something in; a dialog that opens has not.
    if (somethingUnsaved.value && (!form.press.length || dialogs().length)) faults.idle = ''
    const typed = await fillIn()
    // The planning page saves each box as it is left.
    const byItself = visit.sent().length > 0
    if (!somethingUnsaved.value && !byItself) faults.leave = ''
    if (!byItself) {
      save = await findSave(visit)
      if (!save) return { ...faults, save: '' }
      Object.assign(faults, await answered(visit, save, typed))
    }
  } finally {
    await visit.end()
  }

  Object.assign(faults, await sentBy(form, save))
  return faults
}

/** What arrives at a server that takes it: everything typed, and nothing else. */
async function sentBy(form: Form, save: string | null): Promise<Partial<Record<Rule, string>>> {
  const faults: Partial<Record<Rule, string>> = {}
  let visit = await Visit.to(form)
  try {
    const typed = await fillIn()
    const writes: Write[] = []
    const missing = () => {
      writes.push(...visit.sent())
      const all = JSON.stringify(writes.map((write) => write.body))
      const arrived = (value: string) =>
        all.includes(value) || (/^\d{4}-.*T/.test(value) && all.includes(new Date(value).toISOString().slice(0, 16)))
      return typed.filter((box) => box.value && !figures([box, { ...box, value: box.first ?? box.value }]).some(arrived))
    }
    const boxes = boxesIn(place())
    if (save) await pressSave(save)
    // The brew day saves by itself, a moment later; a page of several cards has a Save on each.
    for (let wait = 0; wait < 12 && missing().length; wait++) await new Promise((resolve) => setTimeout(resolve, 100))
    for (const box of missing()) if (missing().includes(box)) await pressNear(boxes[typed.indexOf(box)]!, () => !missing().includes(box))
    const gone = missing()
    if (gone.length) faults.lost = gone.map((box) => `${box.box} ${box.value}`).join(', ')
    if (!save || writes[0]?.method === 'POST') return faults
  } finally {
    await visit.end()
  }

  visit = await Visit.to(form)
  try {
    const text = boxesIn(place()).find((box) => /^(text|textarea|email)$/.test(box.type) && !box.inputMode)
    if (!text) return faults
    visit.server.how = 'refuses'
    await typeInto(text, text.type === 'email' ? 'another@example.org' : 'Another')
    visit.sent()
    await pressSave(save)
    const body = visit.sent()[0]?.body as Record<string, unknown> | undefined
    const names = Object.keys(body ?? {})
    if (names.length > 1 && !body?.base) faults.others = names.join()
  } finally {
    await visit.end()
  }
  return faults
}

/** An empty page of a server that is starting up is not a form to save. */
async function sentUnread(form: Form): Promise<Partial<Record<Rule, string>>> {
  const visit = await Visit.to(form, { unread: true })
  try {
    for (const what of likelySaves(false)) await pressSave(what)
    const over = visit.sent().filter((write) => /PUT|PATCH/.test(write.method))
    return over.length ? { unread: over.map((write) => `${write.method} ${write.path}`).join() } : {}
  } finally {
    await visit.end()
  }
}

const used = new Set<string>()
const nameOf = (form: Form) => [form.page.replace(/\/(\d+|HB-1)(?=\/|$)/, '/:id'), ...form.press].join(' > ')

/** The check for the pages `ofThese` takes: two spec files share them, to run side by side. */
export const checkEveryForm = (ofThese: (path: string) => boolean) => describe.skipIf(!prepared)('every form of', () => {
  beforeEach(() => {
    // A button that saves a file: jsdom makes no address for one.
    URL.createObjectURL = () => 'blob:x'
    URL.revokeObjectURL = () => {}
    atBrewerTime()
    // The app logs every refusal.
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })
  afterEach(() => {
    vi.restoreAllMocks()
    restoreClock()
  })

  // The product pages are being rebuilt.
  const pages = [...new Set(PAGES.map((page) => page.path))].filter((path) => !path.startsWith('/products') && !path.includes('(.*)') && ofThese(path))

  const addresses = pages.flatMap(addressesOf)
  let seen = 0

  it.each(addresses)('%s', async (page) => {
    seen++
    const wrong: string[] = []
    for (const form of await formsOf(page)) {
      const name = nameOf(form)
      let faults: Partial<Record<Rule, string>>
      try {
        faults = await faultsOf(form)
        if (!form.press.length) Object.assign(faults, await sentUnread(form))
      } catch (error) {
        wrong.push(`${name}: ${(error as Error).stack!.split('\n').slice(0, 4).join('|')}`)
        document.body.innerHTML = ''
        continue
      }
      for (const [rule, what] of Object.entries(faults) as [Rule, string][]) {
        const exception = meant(name, rule)
        if (exception) used.add(`${exception} ${rule}`)
        else wrong.push(`${name}: ${RULES[rule]} (${what})`)
      }
    }
    expect(wrong).toEqual([])
  }, 60_000)

  afterAll(() => {
    // Only some of the pages were asked for (`-t`).
    if (seen < addresses.length) return
    const listed = Object.entries(MEANT).filter(([name]) => ofThese(name)).flatMap(([name, rules]) => Object.keys(rules).map((rule) => `${name} ${rule}`))
    expect(listed.filter((one) => !used.has(one)), 'exceptions that are not needed any more').toEqual([])
  })
})
