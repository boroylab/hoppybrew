/**
 * What the question before a profile is deleted says about the batches on it
 * (#245): the ones that are left without it, and of a fermentation profile the
 * ones that keep their plan (#359).
 */
import { useApi } from '@/composables/useApi'
import { batchIdentity } from '@/composables/useBatchLabel'
import type { Batch } from '@/composables/useBatches'
import { tx } from '@/lib/translate'

const FIELDS = {
  equipment: ['equipment_id'],
  mash: ['mash_profile_id'],
  water: ['water_profile_id', 'source_water_profile_id', 'target_water_profile_id'],
  fermentation: ['fermentation_profile_id'],
} as const satisfies Record<string, readonly (keyof Batch)[]>

export type ProfileKind = keyof typeof FIELDS

/** The most batches a question names; the rest are counted. */
const NAMED = 6

const isDone = (batch: Batch) => batch.status === 'complete' || batch.status === 'archived'

/** The batches on a profile: the ones still going first, then the newest. */
export const batchesOnProfile = (batches: readonly Batch[], kind: ProfileKind, id: string | number): Batch[] =>
  batches
    .filter((batch) => FIELDS[kind].some((field) => batch[field] != null && String(batch[field]) === String(id)))
    .sort((a, b) => Number(isDone(a)) - Number(isDone(b)) || Number(b.id) - Number(a.id))

/** "Brew 2 (batch #2), Brew 4 (batch #4) and 3 more". */
function namesOf(batches: readonly Batch[]): string {
  const names = batches.slice(0, NAMED).map((batch) => batchIdentity(batch) ?? tx('Batch #{0}', [batch.id]))
  const more = batches.length - names.length
  const list = names.join(', ')
  return more ? tx('{0} and {1} more', [list, more]) : list
}

export function profileInUseText(batches: readonly Batch[]): string {
  if (!batches.length) return ''
  return tx('These batches use it and are left without it: {0}.', [namesOf(batches)])
}

/** A batch that has started keeps its plan when the profile changes or goes (#359). */
const hasStarted = (batch: Batch) =>
  batch.fermentation_started_at != null || !['planning', 'brewing'].includes(batch.status ?? 'planning')

/** What stays as it is, of the batches on a fermentation profile. */
const keptText = (batches: readonly Batch[]) =>
  batches.length ? tx('These have started and keep their plan: {0}.', [namesOf(batches)]) : ''

/** Which batches a change of the profile reaches, and which not. */
export async function fermentationPlanInUse(id: string | number): Promise<string> {
  const { data } = await useApi().get<Batch[]>('/batches')
  const batches = Array.isArray(data.value) ? batchesOnProfile(data.value, 'fermentation', id) : []
  const waiting = batches.filter((batch) => !hasStarted(batch))
  const started = batches.filter(hasStarted)
  return [
    waiting.length
      ? tx('What you change here also changes the plan of the batches that have not started yet: {0}.', [namesOf(waiting)])
      : '',
    keptText(started),
    started.some((batch) => !isDone(batch))
      ? tx('To change one of those too, open its fermentation page and choose Plan.')
      : '',
  ].filter(Boolean).join(' ')
}

/** Asks for the batches; says so when they could not be read. */
export async function profileInUse(kind: ProfileKind, id: string | number): Promise<string> {
  const { data, error } = await useApi().get<Batch[]>('/batches')
  if (error.value) return tx('Your batches could not be read, so HoppyBrew does not know which of them use it.')
  const batches = batchesOnProfile(data.value ?? [], kind, id)
  if (kind !== 'fermentation') return profileInUseText(batches)
  return [profileInUseText(batches.filter((batch) => !hasStarted(batch))), keptText(batches.filter(hasStarted))]
    .filter(Boolean).join(' ')
}
