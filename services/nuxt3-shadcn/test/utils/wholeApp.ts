/**
 * The whole app on a page of it, in front of a server that answers like a real
 * one: `test/fixtures/brewery.json` has the answers of a demo brewery, made by
 * `services/backend/tests/brewery_for_the_forms.py`.
 *
 * Nothing here knows a page or a form. The pages come from `pages/`, and what
 * Nuxt imports by itself from the two lists `nuxt prepare` writes.
 */
import { existsSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, h, type Component, type FunctionalComponent } from 'vue'
import { createMemoryHistory, createRouter, RouterView, useRoute, type Router } from 'vue-router'
import authPlugin from '@/plugins/auth.client'
import { useToast } from '@/composables/useToast'
import brewery from '../fixtures/brewery.json'
import { specGlobals } from './specGlobals'

const root = resolve(__dirname, '../..')
const generated = (file: string) => join(root, '.nuxt', file)
/** Without them (`npm install` writes them) nothing of this can run. */
export const prepared = existsSync(generated('components.d.ts')) && existsSync(generated('imports.d.ts'))

type Module = Record<string, unknown>
const modules = import.meta.glob<Module>(['/components/**/*.vue', '/components/ui/**/index.ts', '/pages/**/*.vue'])
const scripts = import.meta.glob<Module>(['/composables/**/*.ts', '/utils/**/*.ts'], { eager: true })

/** `pages/batches/[id]/index.vue` is `/batches/:id`. */
export const PAGES = Object.keys(modules)
  .filter((file) => file.startsWith('/pages/'))
  .map((file) => {
    const path = file.slice('/pages'.length, -'.vue'.length).replace(/\/index$/, '') || '/'
    return { file, path: path.replace(/\[\.\.\.(\w+)\]/, ':$1(.*)*').replace(/\[(\w+)\]/g, ':$1') }
  })
  // `/recipes/newRecipe` before `/recipes/:id`; Nuxt sorts them the same way.
  .sort((a, b) => a.path.split(':').length - b.path.split(':').length || a.path.localeCompare(b.path))

function autoImports(router: Router): Record<string, unknown> {
  const names: Record<string, unknown> = {}
  for (const line of readFileSync(generated('imports.d.ts'), 'utf8').split('\n')) {
    const [, list, from] = /^export \{ (.+) \} from '\.\.\/(.+?)(?:\.ts)?';?$/.exec(line) ?? []
    const module = scripts[`/${from}.ts`] ?? scripts[`/${from}/index.ts`]
    if (module) for (const name of list!.split(', ')) names[name] = module[name]
  }
  names.useRouter = () => router
  names.useRoute = () => {
    try {
      return useRoute() ?? router.currentRoute.value
    } catch {
      return router.currentRoute.value
    }
  }
  names.navigateTo = (to: string) => router.push(to)
  names.definePageMeta = () => {}
  names.useHead = () => {}
  names.$fetch = async (address: string, init: RequestInit = {}) => {
    const answer = (await (specGlobals.fetch as unknown as typeof fetch)(address, init))
    if (!answer.ok) throw Object.assign(new Error(answer.statusText), { status: answer.status, data: await answer.json() })
    return answer.json()
  }
  names.useNuxtApp = () => ({ $toast: useToast() })
  return Object.assign(specGlobals, names) && names
}

/** The components a template may name without importing them. */
async function registered(): Promise<Record<string, Component>> {
  const found: Record<string, Component> = {}
  for (const [, name, file, part] of readFileSync(generated('components.d.ts'), 'utf8').matchAll(
    /^export const (\w+): typeof import\(["']\.\.(\/components\/[^"']+)["']\)\[['"](\w+)['"]\]/gm
  )) {
    const load = modules[file!] ?? modules[`${file}.ts`] ?? modules[`${file}/index.ts`]
    if (!name!.startsWith('Lazy') && load) found[name!] = (await load())[part!] as Component
  }
  return found
}

export interface Write {
  method: string
  path: string
  body: unknown
}

const sentBody = (body: unknown) =>
  typeof body === 'string' && /^[[{]/.test(body) ? JSON.parse(body) : body instanceof URLSearchParams ? Object.fromEntries(body) : body

/** The server: answers a GET from the brewery, and a write as `how` says. */
export function breweryServer() {
  const waiting: (() => void)[] = []
  /** What was written since, over the brewery. */
  const kept: Module = {}
  const has = (path: string) => kept[path] ?? (brewery as Module)[path]
  /** The row a write is about, or one like it: `/batches/1/scale` answers with batch 1. */
  function rowOf(path: string): [string, object] | undefined {
    const [, list, id] = /^(.+)\/(\d+)$/.exec(path) ?? []
    const found = has(path) ?? has(list!)
    if (Array.isArray(found)) return [path, found.find((row) => row.id === Number(id)) ?? found[0]]
    if (found) return [path, found as object]
    return path.length > 1 ? rowOf(path.slice(0, path.lastIndexOf('/'))) : undefined
  }
  const server = {
    writes: [] as Write[],
    /** What was asked for and is not in the brewery. */
    unknown: new Set<string>(),
    how: 'keeps' as 'keeps' | 'refuses' | 'offline' | 'silent',
    /** It is starting up: only who is signed in can be read. */
    unread: false,
    /** Answer what `silent` left waiting, with a no. */
    release: () => waiting.splice(0).forEach((go) => go()),
    async fetch(input: unknown, init: RequestInit = {}): Promise<Response> {
      const url = new URL(String((input as Request).url ?? input), 'http://localhost:8000')
      const path = url.pathname.replace(/^\/api(?=\/)/, '').replace(/\/$/, '')
      const method = (init.method ?? 'GET').toUpperCase()
      if (server.how === 'offline') {
        if (method !== 'GET') server.writes.push({ method, path, body: init.body })
        throw new TypeError('Failed to fetch')
      }
      const answer = (status: number, body: unknown) =>
        ({
          ok: status < 400, status, statusText: '', url: url.href, redirected: false,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => structuredClone(body),
          text: async () => JSON.stringify(body),
          blob: async () => new Blob([]),
          clone() { return this },
        }) as unknown as Response
      const asked = `${method} ${path}`
      if (asked in brewery) return answer(200, (brewery as Module)[asked])
      if (method !== 'GET') {
        server.writes.push({ method, path, body: sentBody(init.body) })
        if (server.how === 'silent') await new Promise<void>((resolve) => waiting.push(resolve))
        if (server.how !== 'keeps') return answer(422, { detail: 'The server does not take this.' })
        const changes = { ...(sentBody(init.body) as Module | undefined) }
        delete changes.base
        const [at, row] = rowOf(path) ?? [path, {}]
        // A new row of a list has a number of its own.
        const made = method === 'POST' && Array.isArray(has(path)) ? { id: 9000 + server.writes.length } : {}
        const saved = { ...row, ...made, ...changes }
        if (method !== 'POST' && at === path) kept[path] = saved
        return answer(200, saved)
      }
      if (server.unread && !path.startsWith('/auth')) return answer(503, { detail: 'Starting up.' })
      if (has(path)) return answer(200, has(path))
      server.unknown.add(path)
      return answer(404, { detail: 'Not Found' })
    },
  }
  return server
}

const slotOnly: FunctionalComponent = (_, { slots }) => slots.default?.()

let names: Record<string, Component> | null = null

/** Open the app on `address`. */
export async function openApp(address: string, server: ReturnType<typeof breweryServer>) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: PAGES.map(({ file, path }) => ({ path, component: modules[file] as never })),
  })
  const imported = autoImports(router)
  specGlobals.fetch = server.fetch as never
  // What a lost connection says, and a write that is refused for its session.
  specGlobals.useRuntimeConfig = () => ({ public: { API_BASE_URL: 'http://localhost:8000' } })
  ;(authPlugin as unknown as () => void)()
  names ??= await registered()
  await router.push(address)
  Element.prototype.scrollIntoView ??= () => {}
  Element.prototype.hasPointerCapture ??= () => false
  const App = (await import('@/app.vue')).default
  const wrapper: VueWrapper = mount(App, {
    attachTo: document.body,
    global: {
      // A template may use what Nuxt imports too: `@click="navigateTo('/x')"`.
      config: { warnHandler: () => {}, globalProperties: imported as never },
      plugins: [router],
      components: {
        ...names,
        NuxtLayout: slotOnly,
        NuxtPage: RouterView,
        NuxtLink: defineComponent({
          props: { to: { type: [String, Object], default: '' } },
          setup: (props, { slots }) => () => h('a', { href: router.resolve(props.to || '/').href, onClick: (e: Event) => { e.preventDefault(); router.push(props.to || '/').catch(() => {}) } }, slots.default?.({})),
        }),
        ClientOnly: slotOnly,
        Icon: (props: { name?: string }) => h('i', { 'data-icon': props.name }),
      },
    },
  })
  await settled()
  return { wrapper, router }
}

const ID_OF: Record<string, string> = {
  '/products': '/supplier-products', '/profiles/mash': '/mash', '/profiles/fermentation': '/fermentation-profiles',
}

/**
 * Where a page is: `/batches/:id` with every batch the server knows, as the page
 * of a batch that ferments has other forms than that of one that is planned.
 */
export function addressesOf(path: string): string[] {
  if (!path.includes(':')) return [path]
  if (path.endsWith('/orders/:ref')) return [path.replace(':ref', 'HB-1')]
  const parent = path.slice(0, path.indexOf('/:'))
  const known = new RegExp(`^${ID_OF[parent] ?? parent}/(\\d+)$`)
  const numbers = Object.keys(brewery).flatMap((url) => known.exec(url)?.[1] ?? [])
  return (numbers.length ? numbers : ['1']).map((number) => path.replace(/:\w+(\(\.\*\)\*)?/, number))
}

/** Whatever the page still loads or opens has been done. */
export async function settled(rounds = 3): Promise<void> {
  for (let n = 0; n < rounds; n++) {
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 1))
  }
  await flushPromises()
}
