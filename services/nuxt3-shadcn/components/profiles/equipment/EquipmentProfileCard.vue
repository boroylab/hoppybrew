<script setup lang="ts">
/**
 * One equipment profile's card: what the pot holds, its losses, and what the
 * brews on it measured. Extracted from pages/profiles/equipment/index.vue
 * (#66); the buttons only say which action was asked for.
 *
 * Measured, offered, never overwritten (#457): where a figure the brews on
 * this gear measured differs from the one typed into the profile, the card
 * offers it with a "Use measured" button and asks once more before sending
 * `apply-measured`. The page saves only that one field.
 */
import { computed, ref } from 'vue'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  equipmentMeasuredRows,
  hasEquipmentMeasurements,
  measuredSuggestions,
  type MeasuredSuggestion,
} from '@/composables/brewVolumes'
import EquipmentDeadSpaceNote from '@/components/profiles/equipment/EquipmentDeadSpaceNote.vue'
import {
  equipmentLitres as litres,
  equipmentPercent as percent,
  equipmentUsableVolume,
  type EquipmentProfileRow,
} from '@/composables/equipmentProfilePage'
import {
  efficiencyText,
  lossSourceLabel,
  planningLosses,
} from '@/composables/useBatchEquipmentSelection'
import { plural } from '@/lib/plural'
import { useCurrentUser } from '@/composables/useCurrentUser'

// A viewer may only read: no button that the server would refuse.
const { readOnly } = useCurrentUser()

const props = defineProps<{ equipmentItem: EquipmentProfileRow }>()
const emit = defineEmits<{
  duplicate: [item: EquipmentProfileRow]
  edit: [item: EquipmentProfileRow]
  delete: [item: EquipmentProfileRow]
  'apply-measured': [item: EquipmentProfileRow, suggestion: MeasuredSuggestion]
  'forget-ramps': [item: EquipmentProfileRow]
}>()

/** Measured, else the profile's own: the figure planning shows too (#310). */
const efficiency = computed(() => planningLosses(props.equipmentItem).brewhouseEfficiency)
const suggestions = computed(() => measuredSuggestions(props.equipmentItem))
/** The suggestion waiting for its "Set it", if any. */
const confirming = ref<string | null>(null)

/** The ramps the brew days taught it, coolest first. */
const ramps = computed(() =>
  Object.entries(props.equipmentItem.heat_profile?.ramps ?? {})
    .map(([temp, { avgMin, n }]) => ({ temp: Number(temp), avgMin, n }))
    .sort((a, b) => a.temp - b.temp)
)
const askForget = ref(false)

function forget() {
  askForget.value = false
  emit('forget-ramps', props.equipmentItem)
}

function apply(suggestion: MeasuredSuggestion) {
  confirming.value = null
  emit('apply-measured', props.equipmentItem, suggestion)
}
</script>

<template>
  <!-- The whole card opens it for editing; a viewer has nothing to open. -->
  <Card class="relative" :class="{ 'transition-shadow hover:shadow-lg': !readOnly }">
    <CardHeader>
      <!-- The buttons go below a long name: beside it, Delete was off the card. -->
      <div class="flex flex-wrap items-start justify-between gap-2">
        <div class="min-w-0 flex-1 basis-40">
          <CardTitle class="flex flex-wrap items-center gap-2 [overflow-wrap:anywhere]">
            <button
              v-if="!readOnly" type="button" data-testid="equipment-open"
              class="text-left after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:rounded-lg focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-ring"
              @click="emit('edit', equipmentItem)">
              {{ equipmentItem.name }}
            </button>
            <template v-else>{{ equipmentItem.name }}</template>
            <Badge v-if="equipmentItem.version" variant="secondary">
              v{{ equipmentItem.version }}
            </Badge>
          </CardTitle>
          <CardDescription v-if="equipmentItem.notes">
            {{ equipmentItem.notes }}
          </CardDescription>
        </div>

        <div v-if="!readOnly" class="relative z-10 ml-auto flex gap-1">
          <Button
            variant="ghost"
            size="sm"
            title="Duplicate"
            @click="emit('duplicate', equipmentItem)"
          >
            <Icon name="lucide:copy" class="h-3 w-3" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            title="Edit"
            @click="emit('edit', equipmentItem)"
          >
            <Icon name="lucide:pen-line" class="h-3 w-3" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            title="Delete"
            @click="emit('delete', equipmentItem)"
          >
            <Icon name="lucide:trash" class="h-3 w-3 text-destructive" />
          </Button>
        </div>
      </div>
    </CardHeader>

    <CardContent class="space-y-4">
      <!--
        What the pot is, not what you brew in it (#451). Batch size and
        boil size used to be the first two tiles here, and they are the
        reason this page listed 40 near-identical copies of five kettles:
        they belong to the recipe.
      -->
      <div class="grid grid-cols-2 gap-4 text-sm">
        <div>
          <div class="text-muted-foreground">Holds up to</div>
          <div class="font-medium" data-testid="equipment-capacity">
            {{ litres(equipmentItem.max_volume) }}
          </div>
        </div>
        <div>
          <div class="text-muted-foreground">Usable per brew</div>
          <div class="font-medium">
            {{ litres(equipmentUsableVolume(equipmentItem)) }}
          </div>
        </div>
        <div>
          <div class="text-muted-foreground">Mash tun</div>
          <div class="font-medium">
            {{ litres(equipmentItem.tun_volume) }}
          </div>
        </div>
        <div>
          <div class="text-muted-foreground">Brewhouse efficiency</div>
          <div class="font-medium" data-testid="equipment-efficiency">
            {{ efficiencyText(equipmentItem) ?? 'Not set' }}
            <span v-if="efficiency" class="block text-xs font-normal text-muted-foreground">{{
              lossSourceLabel(efficiency)
            }}</span>
          </div>
        </div>
      </div>

      <!-- Loss Summary -->
      <div class="pt-2 border-t">
        <div class="text-sm text-muted-foreground mb-2">Loss Profile</div>
        <div class="grid grid-cols-2 gap-2 text-xs">
          <!--
            `litres()` rather than a bare `{{ value }}L`: a null rendered
            "Mash tun: L", which is neither a number nor an admission
            that there is not one.
          -->
          <div>Trub/Chiller: {{ litres(equipmentItem.trub_chiller_loss) }}</div>
          <div>Left in the mash tun: {{ litres(equipmentItem.mash_tun_loss) }}</div>
          <div>Evaporation: {{ percent(equipmentItem.evap_rate, '/hr') }}</div>
        </div>
        <EquipmentDeadSpaceNote :equipment="equipmentItem" class="mt-2" />
      </div>

      <!--
        Measured, not typed in (#457). The figures above are what someone
        entered (or what an import said: 0 %/hr evaporation on every
        profile); these are what the brew-day volumes of the brews on this
        gear add up to, with how many brews each one rests on.
      -->
      <div class="pt-2 border-t" data-testid="equipment-measured">
        <div class="text-sm text-muted-foreground mb-2">Measured on brew days</div>
        <p
          v-if="!hasEquipmentMeasurements(equipmentItem.measured_from_brews)"
          class="text-xs text-muted-foreground"
        >
          Not measured yet. Record the volumes on a batch brewed on this
          gear and the real evaporation, losses and efficiency show up here.
        </p>
        <dl v-else class="space-y-1 text-xs">
          <div
            v-for="row in equipmentMeasuredRows(equipmentItem.measured_from_brews)"
            :key="row.key"
            class="flex items-baseline justify-between gap-3"
          >
            <dt class="min-w-0">{{ row.label }}</dt>
            <dd class="shrink-0 text-right">
              <span v-if="row.value" class="font-medium tabular-nums">{{ row.value }}</span>
              <span class="text-muted-foreground" :class="row.value ? 'ml-1' : 'italic'">{{
                row.basis
              }}</span>
            </dd>
          </div>
        </dl>

        <!-- The measured figures that differ from the typed ones, offered. -->
        <div
          v-if="suggestions.length && !readOnly"
          class="relative z-10 mt-3 space-y-2"
          data-testid="equipment-suggestions"
        >
          <p class="text-xs text-muted-foreground">
            Your brews measured something different from what this profile
            says. The batch planner already plans with the measured figures;
            copy one across to make it the profile's own setting too.
          </p>
          <div
            v-for="s in suggestions"
            :key="s.field"
            class="rounded-md border p-2 text-xs"
            :data-testid="`equipment-suggestion-${s.field}`"
          >
            <div class="flex flex-wrap items-baseline justify-between gap-x-3">
              <span class="font-medium">{{ s.label }}</span>
              <span class="tabular-nums">
                {{ s.measured }}
                <span class="text-muted-foreground">{{ s.basis }}</span>
              </span>
            </div>
            <p class="text-muted-foreground">Profile says {{ s.current }}.</p>
            <div v-if="confirming === s.field" class="mt-2 space-y-2">
              <p>Set {{ s.label.toLowerCase() }} to {{ s.measured }} on this profile?</p>
              <div class="flex gap-2">
                <Button
                  size="sm"
                  class="h-10 flex-1 sm:flex-none"
                  :data-testid="`equipment-suggestion-confirm-${s.field}`"
                  @click="apply(s)"
                >
                  Set it
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  class="h-10 flex-1 sm:flex-none"
                  @click="confirming = null"
                >
                  Cancel
                </Button>
              </div>
            </div>
            <Button
              v-else
              variant="outline"
              size="sm"
              class="mt-2 h-10 w-full sm:w-auto"
              :data-testid="`equipment-suggestion-use-${s.field}`"
              @click="confirming = s.field"
            >
              Use measured
            </Button>
          </div>
        </div>
      </div>

      <!-- What "Save these ramps" on a brew day taught it (#355). -->
      <div v-if="ramps.length" class="pt-2 border-t text-xs" data-testid="equipment-ramps">
        <div class="text-sm text-muted-foreground mb-2">Learned heating times of the mash</div>
        <dl class="space-y-1">
          <div v-for="ramp in ramps" :key="ramp.temp" class="flex items-baseline justify-between gap-3">
            <dt>Up to {{ ramp.temp }} °C</dt>
            <dd class="text-right">
              <span class="font-medium tabular-nums">{{ ramp.avgMin }} min</span>
              <span class="ml-1 text-muted-foreground">over {{ plural(ramp.n, 'brew') }}</span>
            </dd>
          </div>
        </dl>
        <template v-if="!readOnly">
          <div v-if="askForget" class="relative z-10 mt-2 space-y-2">
            <p>Forget these times? Mashes on this equipment are then planned without them.</p>
            <div class="flex gap-2">
              <Button size="sm" class="h-10 flex-1 sm:flex-none" data-testid="equipment-ramps-confirm" @click="forget">Forget them</Button>
              <Button variant="outline" size="sm" class="h-10 flex-1 sm:flex-none" @click="askForget = false">Cancel</Button>
            </div>
          </div>
          <Button v-else variant="outline" size="sm" class="relative z-10 mt-2 h-10 w-full sm:w-auto" data-testid="equipment-ramps-forget" @click="askForget = true">
            Forget these times
          </Button>
        </template>
      </div>
    </CardContent>
  </Card>
</template>
