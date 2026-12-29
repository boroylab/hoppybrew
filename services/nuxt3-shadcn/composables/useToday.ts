/**
 * Today on the reader's calendar, "2027-01-01", also on a page left open over
 * midnight (#454). A browser holds a hidden page's timer back, so it looks
 * again when the page is shown.
 */
import { onBeforeUnmount, onMounted, readonly, ref } from 'vue'
import { calendarDay } from '@/composables/calendarDay'

const CHECK_EVERY_MS = 30_000

export function useToday() {
  const today = ref(calendarDay(new Date())!)
  const look = () => {
    today.value = calendarDay(new Date())!
  }
  let timer: ReturnType<typeof setInterval> | undefined
  onMounted(() => {
    timer = setInterval(look, CHECK_EVERY_MS)
    document.addEventListener('visibilitychange', look)
  })
  onBeforeUnmount(() => {
    clearInterval(timer)
    document.removeEventListener('visibilitychange', look)
  })
  return { today: readonly(today), look }
}
