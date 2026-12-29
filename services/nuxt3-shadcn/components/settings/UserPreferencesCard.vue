<template>
  <Card>
    <CardHeader>
      <CardTitle>User Preferences</CardTitle>
      <CardDescription>
        HoppyBrew works in litres, kilograms, °C, specific gravity (SG) and euros. What it can show another way is chosen here.
      </CardDescription>
    </CardHeader>
    <CardContent class="space-y-6">
      <!-- A viewer reads the install's preferences but cannot change them
           (#568): their choices stay in this browser, and this says so
           instead of a save the API refuses out of sight. -->
      <Alert v-if="userPrefs.localOnly.value" data-testid="preferences-local-only">
        <AlertTitle>Saved in this browser only</AlertTitle>
        <AlertDescription>
          You are signed in as a viewer. These units apply on this device only;
          the install's preferences are set by a brewer or an administrator.
        </AlertDescription>
      </Alert>

      <!-- VAT rate (2.1.1): the install's, blank by default. It used to be a
           fixed 20 % nobody could change. A viewer sees it but cannot change
           it: it is money, not a display unit. -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="vat-rate">VAT rate (%)</Label>
          <Input
            id="vat-rate"
            v-model="vatText"
            inputmode="decimal"
            placeholder="None"
            autocomplete="off"
            :disabled="userPrefs.localOnly.value"
            :aria-invalid="vatError ? 'true' : undefined"
            aria-describedby="vat-rate-help"
            data-testid="vat-rate"
            @blur="commitVatRate"
            @keydown.enter.prevent="commitVatRate" />
          <p v-if="vatError" class="text-xs text-destructive" data-testid="vat-rate-error">{{ vatError }}</p>
          <p id="vat-rate-help" class="text-xs text-muted-foreground">
            Prices include VAT, and this rate works out the part without it. Each new
            order keeps the rate it was placed at. Leave it blank if you pay no VAT.
          </p>
        </div>

        <div class="space-y-2">
          <Label for="home-country">Your country</Label>
          <Select :model-value="home ?? 'none'" @update:model-value="(code) => setHome(code === 'none' ? null : String(code))">
            <SelectTrigger id="home-country" data-testid="home-country"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="none">Not chosen</SelectItem>
              <SelectItem v-for="option in countries" :key="option.value" :value="option.value">{{ option.label }}</SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-muted-foreground">Shops that deliver there come first, and Make it mine compares those.</p>
        </div>
      </div>

      <!-- Temperature. No boxes for gravity, volume, weight or a currency: they changed
           nothing, and come back when they work wherever a figure is shown (#228). -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="temperature-unit">Temperature</Label>
          <Select
            :model-value="userPrefs.preferences.value.temperatureUnit"
            @update:model-value="(val) => userPrefs.updatePreference('temperatureUnit', val)">
            <SelectTrigger id="temperature-unit">
              <SelectValue placeholder="Select temperature unit" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="option in userPrefs.TEMPERATURE_OPTIONS" :key="option.value" :value="option.value">
                {{ option.label }}
              </SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-muted-foreground">Used for kegs, carbonation and how a beer ages. Everything else is in °C, and so is what you type.</p>
        </div>
      </div>

      <!-- Beer Colour -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="color-unit">Beer Colour</Label>
          <Select
            :model-value="userPrefs.preferences.value.colorUnit"
            @update:model-value="(val) => userPrefs.updatePreference('colorUnit', val)">
            <SelectTrigger id="color-unit">
              <SelectValue placeholder="Select colour unit" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="option in userPrefs.COLOR_UNIT_OPTIONS" :key="option.value" :value="option.value">
                {{ option.label }}
              </SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-muted-foreground">Applies across the app (e.g. the Styles page).</p>
        </div>
        <div class="space-y-2">
          <Label for="pressure-unit">Pressure shown first</Label>
          <Select
            :model-value="userPrefs.preferences.value.pressureUnit"
            @update:model-value="(val) => userPrefs.updatePreference('pressureUnit', val)">
            <SelectTrigger id="pressure-unit">
              <SelectValue placeholder="Select pressure unit" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="option in userPrefs.PRESSURE_OPTIONS" :key="option.value" :value="option.value">
                {{ option.label }}
              </SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-muted-foreground">Pressures are always shown in both psi and bar, and every pressure box takes either; this picks the order.</p>
        </div>
      </div>

      <!-- Reset Button -->
      <div class="flex justify-end pt-4 border-t">
        <Button variant="outline" @click="userPrefs.resetPreferences()">
          {{ userPrefs.localOnly.value ? "Use the install's preferences" : 'Reset to Defaults' }}
        </Button>
      </div>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * Settings > User Preferences: VAT rate, country, temperature, colour and pressure, saved as
 * picked: for the whole install by a brewer or admin, in this browser by a
 * viewer (who cannot change the VAT rate).
 */
import { computed, ref, watch } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useHomeCountry } from '@/composables/useHomeCountry'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { parseVatRateInput } from '@/composables/userPreferences/options'
import { countryOptions } from '@/lib/countries'
import { tx } from '@/lib/translate'

const userPrefs = useUserPreferences()
const { home, setHome } = useHomeCountry()
const countries = computed(() => countryOptions(home.value))

// The VAT box holds text while it is typed in; it is kept on blur or Enter.
const vatAsText = (rate: number | null | undefined) => (rate === null || rate === undefined ? '' : String(rate))
const vatText = ref(vatAsText(userPrefs.preferences.value.vatRate))
const vatError = ref<string | null>(null)
watch(
  () => userPrefs.preferences.value.vatRate,
  (rate) => {
    vatText.value = vatAsText(rate)
    vatError.value = null
  }
)

const commitVatRate = () => {
  const rate = parseVatRateInput(String(vatText.value ?? ''))
  if (rate === undefined) {
    vatError.value = tx('Enter a percentage from 0 to 100, or leave the box blank for none.')
    return
  }
  vatError.value = null
  if (rate === (userPrefs.preferences.value.vatRate ?? null)) return
  userPrefs.updatePreference('vatRate', rate)
}
</script>
