/**
 * The Yeast tab on the Tools page: how much yeast for a healthy pitch.
 *
 * Extracted from pages/tools.vue (#66). The page calls this once and keeps
 * the state, so it survives switching tabs. The asking is `useYeastPitch`,
 * shared with the recipe's dialog and the batch's yeast card (#261).
 */
import { ref } from 'vue'
import { useYeastPitch } from '@/composables/useYeastPitch'
import { tx } from '@/lib/translate'
import { PITCH_RATES, YEAST_PACKS, type YeastPack } from '@/lib/yeastPitch'

export function usePitchRateCalculator(path: string) {
  const targetGravity = ref<number>(1.05)
  const batchVolumeYeast = ref<number>(20) // Liters
  const pitchRate = ref<number>(PITCH_RATES.ale)
  const yeastPack = ref<YeastPack>('liquid')

  const { missing, answer, loading, error } = useYeastPitch(
    path,
    { og: tx('Target Gravity'), volume: tx('Batch Volume') },
    () => ({
      og: targetGravity.value,
      volume: batchVolumeYeast.value,
      rate: pitchRate.value,
      pack: YEAST_PACKS[yeastPack.value],
    })
  )

  return {
    targetGravity,
    batchVolumeYeast,
    pitchRate,
    yeastPack,
    yeastMissing: missing,
    yeastAnswer: answer,
    yeastLoading: loading,
    yeastError: error,
  }
}
