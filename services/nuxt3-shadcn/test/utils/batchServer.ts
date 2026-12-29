/**
 * One batch, as `PUT /batches/{id}` and `GET /batches/{id}` treat it: a save
 * with `base` is merged with what is stored (`modules/field_merge.py`), one
 * without goes in whole. A packaging record that would replace a newer figure is
 * refused. `online = false` answers nothing at all.
 */
import { flatten, nest, sameValue } from '@/lib/changes'

/** As `BREW_DAY_PLAN` in modules/batch_service.py. */
const BREW_DAY_PLAN = [
  'water_plan', 'equipment_id', 'mash_profile_id', 'water_profile_id', 'source_water_profile_id', 'target_water_profile_id',
]

type Fields = Record<string, any>

export function batchServer(start: Fields) {
  let tick = Date.parse('2026-12-26T09:00:00Z')
  const stamp = () => new Date((tick += 1000)).toISOString()

  const server = {
    batch: { ...start, updated_at: stamp() } as Fields,
    online: true,
    /** The bodies of the saves, in order. */
    saves: [] as Fields[],
    /** Answer a save with this instead. */
    refuse: null as ((body: Fields) => { status: number; body?: unknown } | null) | null,
    /** Save, but let the answer get lost. */
    loseAnswer: false,

    /** What the brew day state has, by path: `init/heatWater`. */
    state: (path: string) => flatten(server.batch.brew_day_state)[path],

    save({ base, ...body }: Fields) {
      for (const [column, sent] of Object.entries(body)) {
        // Chosen in another phase: not under a brew day that has started.
        if (base?.status && base.status !== server.batch.status && BREW_DAY_PLAN.includes(column)) continue
        if (column === 'style_id') {
          server.batch.recipe = { ...server.batch.recipe, style_id: merged(server.batch.recipe?.style_id, sent, base, column) }
        } else if (column !== 'brew_day_state') server.batch[column] = merged(server.batch[column], sent, base, column)
        else if (!base) server.batch[column] = sent
        else {
          const was = flatten(base[column])
          const now = flatten(server.batch[column])
          for (const [path, value] of Object.entries(flatten(sent))) now[path] = merged(now[path], value, was, path)
          server.batch[column] = nest(Object.fromEntries(Object.entries(now).filter(([, value]) => value !== null)))
        }
      }
      server.batch = { ...server.batch, updated_at: stamp() }
    },

    /** Another device ticks or types something on the brew day. */
    elsewhere(changes: Fields) {
      server.save({ ...changes, base: {} })
    },

    async fetch(url: unknown, init: RequestInit = {}) {
      if (!server.online) throw new TypeError('Failed to fetch')
      let reply: { status: number; body?: unknown } = { status: 200, body: [] }
      if (/\/batches\/[^/]+\/package$/.test(String(url))) {
        const { base = {}, notes: _, ...body } = JSON.parse(String(init.body)) as Fields
        server.saves.push({ base, ...body })
        const clash = Object.keys(body).some((key) => {
          const stored = key === 'kegs' ? kegFacts(server.batch.kegs) : server.batch[key]
          return merged(stored, body[key], base, key) !== body[key] && !sameValue(body[key], base[key])
        })
        if (!clash) server.save({ base, ...body })
        reply = clash
          ? { status: 409, body: { detail: 'This batch was changed on another device' } }
          : { status: 200, body: { batch: structuredClone(server.batch), warnings: [], co2_volumes: null } }
      } else if (/\/batches\/[^/]+$/.test(String(url))) {
        if (init.method === 'PUT') {
          const body = JSON.parse(String(init.body))
          server.saves.push(body)
          const refused = server.refuse?.(body)
          if (!refused) server.save(body)
          if (server.loseAnswer) throw new TypeError('Failed to fetch')
          if (refused) reply = refused
        }
        if (reply.status < 400) reply = { status: 200, body: structuredClone(server.batch) }
      }
      return {
        ok: reply.status < 400,
        status: reply.status,
        statusText: '',
        json: async () => reply.body ?? {},
        text: async () => JSON.stringify(reply.body ?? {}),
      } as unknown as Response
    },
  }
  return server
}

const kegFacts = (kegs: Fields[] = []) => kegs.map(({ label = null, size_l, volume_l }) => ({ label, size_l, volume_l }))

const merged = (stored: unknown, sent: unknown, base: Fields | undefined, key: string) =>
  !base || !(key in base) || sameValue(stored, base[key]) || sameValue(stored, sent)
    ? sent
    : stored
