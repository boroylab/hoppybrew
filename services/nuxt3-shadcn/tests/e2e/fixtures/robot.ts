/**
 * The robot that brews whole beers (specs/whole-beers.spec.ts).
 *
 * It works the pages the way a brewer does and looks at every page it comes
 * to: `look()` wants no error message, no broken text and, on a phone, no text
 * past the edge. After the journey the browser may not have written an error
 * and the server may not have refused anything. These checks are soft: the
 * robot brews on, and the report lists everything it stumbled over.
 */
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import type { APIRequestContext, Locator, Page } from '@playwright/test'
import { expect, test as base } from './test'

export { expect }

/** What a page shows when a value, or a text's value, went missing. */
const BROKEN_TEXT = /\bNaN\b|\bundefined\b|\bnull\b|\bInfinity\b|Invalid Date|\[object |\{\d+(?::t)?\}|\{\{|##/

/**
 * Text somebody on a phone cannot read, because it runs past the edge. Not
 * counted: what stands in a box that scrolls sideways, and what is shortened
 * with three dots.
 */
const textPastTheEdge = () => {
  const cut: string[] = []
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.textContent?.trim()
    const parent = node.parentElement
    if (!text || !parent || parent.closest('svg, script, style, [aria-hidden="true"], [inert]')) continue
    const range = document.createRange()
    range.selectNodeContents(node)
    const box = range.getBoundingClientRect()
    // Nothing drawn, or a menu waiting outside the left edge.
    if (box.width <= 1 || box.height <= 1 || box.right <= 0) continue
    if (box.left >= -1 && box.right <= window.innerWidth + 1) continue
    let excused = getComputedStyle(parent).visibility === 'hidden'
    for (let el: HTMLElement | null = parent; el && !excused; el = el.parentElement) {
      const style = getComputedStyle(el)
      excused =
        style.textOverflow === 'ellipsis' ||
        el.clientWidth <= 1 ||
        (/auto|scroll/.test(style.overflowX) && el.scrollWidth > el.clientWidth)
    }
    if (!excused) cut.push(`"${text.slice(0, 60)}" ends at ${Math.round(box.right)} of ${window.innerWidth} px`)
  }
  return cut
}

/** Every text on the page: what is written, and what boxes and buttons are called. */
const textsOnPage = () => {
  const found = new Set<string>()
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const parent = node.parentElement
    if (!parent || parent.closest('script, style, [translate="no"]')) continue
    if (parent.checkVisibility()) found.add((node.textContent ?? '').replace(/\s+/g, ' ').trim())
  }
  for (const el of document.querySelectorAll('[aria-label], [placeholder], [title]')) {
    if (!el.checkVisibility()) continue
    for (const name of ['aria-label', 'placeholder', 'title']) found.add(el.getAttribute(name)?.trim() ?? '')
  }
  found.delete('')
  return [...found]
}

export class Robot {
  /** Errors the browser wrote, and requests the server refused. */
  readonly trouble: string[] = []
  private pictures = 0

  constructor(
    readonly page: Page,
    readonly api: APIRequestContext,
    private readonly timeZone: string
  ) {
    page.on('pageerror', (error) => this.trouble.push(`error on ${page.url()}: ${error.message}`))
    page.on('console', (message) => {
      if (message.type() === 'error') this.trouble.push(`console on ${page.url()}: ${message.text()}`)
    })
    page.on('response', (response) => {
      if (response.status() >= 400) {
        this.trouble.push(`${response.request().method()} ${response.url()}: ${response.status()}`)
      }
    })
  }

  /** `2026-12-27`: the brewer's day so many days ago. */
  day(ago: number): string {
    const today = new Intl.DateTimeFormat('en-CA', { timeZone: this.timeZone }).format(new Date())
    const day = new Date(`${today}T12:00:00Z`)
    day.setUTCDate(day.getUTCDate() - ago)
    return day.toISOString().slice(0, 10)
  }

  /** The same day as the pages write it: `27 Dec 2026`, or `27 Dec` without the year. */
  shown(ago: number, year = true): string {
    return new Date(`${this.day(ago)}T12:00:00Z`).toLocaleDateString('en-GB', {
      day: 'numeric', month: 'short', timeZone: 'UTC', ...(year ? { year: 'numeric' } : {}),
    })
  }

  /**
   * Look the page over as it is now. Nothing the robot brews deserves a
   * warning. ROBOT_PICTURES=<folder> keeps a picture of every page looked at.
   */
  async look(where: string): Promise<void> {
    const folder = process.env.ROBOT_PICTURES
    if (folder) {
      mkdirSync(folder, { recursive: true })
      const name = `${test.info().title} ${String(++this.pictures).padStart(2, '0')} ${where}`
      await this.page.screenshot({ path: join(folder, `${name.replace(/\W+/g, '-')}.png`), fullPage: true })
    }
    const alerts = (await this.page.getByRole('alert').filter({ visible: true }).allInnerTexts())
      .filter((text) => text.trim())
    expect.soft(alerts, `${where}: warnings nobody expects here`).toEqual([])

    const broken = (await this.page.evaluate(textsOnPage)).filter((text) => BROKEN_TEXT.test(text))
    expect.soft(broken, `${where}: broken text`).toEqual([])

    if ((this.page.viewportSize()?.width ?? 0) < 640) {
      expect.soft(await this.page.evaluate(textPastTheEdge), `${where}: text past the edge of the phone`).toEqual([])
    }
  }

  /** Do something and wait until the server has saved it. */
  async saves(method: 'POST' | 'PUT' | 'PATCH', path: RegExp, action: () => Promise<unknown>): Promise<void> {
    const saved = this.page.waitForResponse(
      (response) => response.request().method() === method && path.test(new URL(response.url()).pathname)
    )
    await action()
    const response = await saved
    expect(response.ok(), `${method} ${response.url()}: ${response.status()}`).toBe(true)
  }

  /** Choose from one of the app's own lists. */
  async choose(list: Locator, option: string): Promise<void> {
    await list.click()
    await this.page.getByRole('option', { name: option, exact: true }).click()
  }

  /** Fill in a form by the names of its boxes. */
  async fill(form: Page | Locator, boxes: Record<string, string>): Promise<void> {
    for (const [label, value] of Object.entries(boxes)) {
      const box = form.getByLabel(label, { exact: true })
      if (await box.evaluate((el) => el.tagName === 'SELECT')) await box.selectOption({ label: value })
      else await box.fill(value)
    }
  }

  /** The texts on the page that have a translation in `words` and still stand there in English. */
  async leftInEnglish(words: Record<string, unknown>): Promise<string[]> {
    const texts = (await this.page.evaluate(textsOnPage)).filter((text) => /[a-z]{3}/i.test(text))
    const patterns = Object.entries(words)
      .filter(([english, translated]) => translated !== english && english.replace(/\{\d+(:t)?\}/g, '').length > 8 && /\{\d/.test(english))
      .map(([english]) => new RegExp(`^${english.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{\d+(:t)?\}/g, '.+')}$`))
    return texts.filter(
      (text) =>
        (Object.hasOwn(words, text) && words[text] !== text) || patterns.some((pattern) => pattern.test(text))
    )
  }
}

export const test = base.extend<{ robot: Robot }>({
  robot: async ({ page, api, timezoneId }, use) => {
    const robot = new Robot(page, api, timezoneId ?? Intl.DateTimeFormat().resolvedOptions().timeZone)
    await use(robot)
    expect.soft(robot.trouble, 'errors in the browser and refused requests').toEqual([])
  },
})
