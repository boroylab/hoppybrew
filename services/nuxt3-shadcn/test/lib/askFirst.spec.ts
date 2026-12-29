/**
 * "Are you sure?" from anywhere, in the app's own dialog. The browser's
 * confirm() had an "OK" in the browser's language, and alert() stopped the app.
 */
import { readFileSync, readdirSync } from 'node:fs'
import { join, resolve as resolvePath } from 'node:path'
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import AskFirst from '@/components/AskFirst.vue'
import { askFirst } from '@/lib/askFirst'

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

describe('askFirst', () => {
  it('shows what happens, with buttons that say so, and answers', async () => {
    const wrapper = mount(AskFirst, { attachTo: document.body })
    for (const [label, sure] of [['Keep it', false], ['Delete recipe', true]] as const) {
      const answer = askFirst({ title: 'Delete House Ale?', description: 'This cannot be undone.', confirmLabel: 'Delete recipe' })
      await settle()
      const box = document.querySelector('[role="alertdialog"]')!
      expect(box.textContent).toContain('Delete House Ale?')
      expect(box.textContent).toContain('This cannot be undone.')
      const buttons = [...box.querySelectorAll('button')]
      expect(buttons.map((b) => b.textContent?.trim())).toEqual(['Keep it', 'Delete recipe'])
      buttons.find((b) => b.textContent?.trim() === label)!.click()
      expect(await answer).toBe(sure)
      await settle()
    }
    wrapper.unmount()
  })

  it('is a no when nobody can be asked', async () => {
    expect(await askFirst({ title: 'Delete it?' })).toBe(false)
  })

  it('is what the app uses: no confirm() or alert() of the browser is left', () => {
    const root = resolvePath(__dirname, '../..')
    const left = ['app.vue', 'components', 'composables', 'layouts', 'lib', 'pages', 'plugins'].flatMap((part) =>
      (part.includes('.') ? [part] : readdirSync(join(root, part), { recursive: true, encoding: 'utf8' }).map((f) => join(part, f)))
        .filter((file) => /\.(vue|ts)$/.test(file))
        .filter((file) => {
          const code = readFileSync(join(root, file), 'utf8').split(/\/\*[\s\S]*?\*\/|<!--[\s\S]*?-->|\/\/.*/).join('')
          return /(?<![\w.]|function )(window\.)?(confirm|alert|prompt)\(/.test(code)
        })
    )
    expect(left).toEqual([])
  })
})
