/**
 * How a stored Celsius value is written (`formatKegTemp`): "3 °C", or with
 * Fahrenheit chosen in Settings "37.4 °F (3 °C)".
 */
import { useUserPreferences } from '@/composables/useUserPreferences'
import { formatKegTemp } from '@/lib/carbonationGuide'

export const useTemperatureText = () => {
  const { preferences } = useUserPreferences()
  return (celsius: number, upTo?: number): string =>
    formatKegTemp(celsius, preferences.value?.temperatureUnit === 'fahrenheit' ? 'fahrenheit' : 'celsius', upTo)
}
