/**
 * A batch's tasks and its schedule.
 *
 * Internal to `composables/useBatches`, which is the public face of these
 * modules and re-exports what callers use. This folder is not auto-imported
 * by Nuxt (only the top level of `composables/` is).
 */

import { calendarDay } from '@/composables/calendarDay'
import type { BatchDates, BatchScheduleItem, BatchTask, BatchTaskCreate, BatchTaskUpdate } from './types'

export function batchTaskRequests(api: ReturnType<typeof useApi>) {
  // ── Tasks ────────────────────────────────────────────────────────────────────

  async function fetchTasks(batchId: string | number): Promise<BatchTask[]> {
    const response = await api.get<BatchTask[]>(`/batches/${batchId}/tasks`)
    return response.data.value ?? []
  }

  // Every batch's days and phases in one request (keyed by batch id): what is
  // recorded, planned or estimated is decided on the server (#241).
  async function fetchBatchDates(): Promise<Record<string, BatchDates>> {
    const query = new URLSearchParams({
      today: calendarDay(new Date())!,
      tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
    })
    const response = await api.get<Record<string, BatchDates>>(`/batch-dates?${query}`)
    // No days known is not the same as no days.
    if (response.error.value) throw new Error(response.error.value)
    return response.data.value ?? {}
  }

  async function createTask(batchId: string | number, data: BatchTaskCreate): Promise<BatchTask | null> {
    const response = await api.post<BatchTask>(`/batches/${batchId}/tasks`, data)
    return response.data.value ?? null
  }

  /** A new day can be the batch's own date (#393), which the time zone is for. `onRefused` gets the reason. */
  async function updateTask(
    batchId: string | number,
    taskId: number,
    data: BatchTaskUpdate,
    onRefused?: (reason: string) => void
  ): Promise<BatchTask | null> {
    const zone = data.scheduled_date
      ? `?tz=${encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone)}`
      : ''
    const response = await api.patch<BatchTask>(`/batches/${batchId}/tasks/${taskId}${zone}`, data)
    if (response.error.value) onRefused?.(response.error.value)
    return response.data.value ?? null
  }

  async function deleteTask(batchId: string | number, taskId: number): Promise<boolean> {
    const response = await api.delete(`/batches/${batchId}/tasks/${taskId}`)
    return !response.error.value
  }

  async function reorderTasks(batchId: string | number, orderedIds: number[]): Promise<BatchTask[]> {
    const response = await api.put<BatchTask[]>(`/batches/${batchId}/tasks/reorder`, { ordered_ids: orderedIds })
    return response.data.value ?? []
  }

  // ── Schedule ─────────────────────────────────────────────────────────────────

  async function fetchSchedule(batchId: string | number): Promise<BatchScheduleItem[]> {
    const response = await api.get<BatchScheduleItem[]>(`/batches/${batchId}/schedule`)
    return response.data.value ?? []
  }

  async function saveSchedule(batchId: string | number, items: BatchScheduleItem[]): Promise<BatchScheduleItem[]> {
    const response = await api.put<BatchScheduleItem[]>(`/batches/${batchId}/schedule`, items)
    return response.data.value ?? []
  }

  return {
    fetchTasks,
    fetchBatchDates,
    createTask,
    updateTask,
    deleteTask,
    reorderTasks,
    fetchSchedule,
    saveSchedule,
  }
}
