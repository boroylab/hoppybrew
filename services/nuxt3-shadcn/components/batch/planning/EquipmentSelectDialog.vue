<script setup lang="ts">
/**
 * The "Select Equipment" dialog opened from the Equipment card's pencil.
 *
 * Extracted from BatchPlanningPhase.vue (#66). Presentational: the list, the
 * loading flag and the highlighted id come from `useBatchEquipmentSelection`
 * in the parent; picking a row emits `select`, the button emits `confirm`.
 */
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { efficiencyText, type EquipmentProfileSummary } from '@/composables/useBatchEquipmentSelection'
import { tx } from '@/lib/translate'

defineProps<{
  loading: boolean
  /** Why the list could not be loaded. */
  problem?: string
  profiles: EquipmentProfileSummary[]
  selectedId: string | null
}>()

const open = defineModel<boolean>('open', { default: false })

const emit = defineEmits<{
  select: [equip: EquipmentProfileSummary]
  confirm: []
  retry: []
}>()

/** The same figure as on the profile's card, and none when it is not known (#310). */
function efficiencyOf(equip: EquipmentProfileSummary) {
  const efficiency = efficiencyText(equip)
  return efficiency ? tx('{0} efficiency', [efficiency]) : tx('efficiency not set')
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Select Equipment</DialogTitle>
        <DialogDescription>
          Choose your brewing equipment profile
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 py-4">
        <div v-if="loading" class="flex justify-center py-8">
          <Icon name="mdi:loading" class="h-8 w-8 animate-spin text-primary" />
        </div>

        <div v-else-if="problem && profiles.length === 0" class="space-y-3 py-6 text-center" role="alert">
          <p class="text-sm text-destructive">The equipment could not be loaded. <span>{{ problem }}</span></p>
          <Button variant="outline" @click="emit('retry')">Load the equipment again</Button>
        </div>

        <div v-else-if="profiles.length === 0" class="text-center py-6">
          <Icon name="mdi:kettle-alert" class="h-12 w-12 mx-auto mb-3 text-muted-foreground/50" />
          <p class="text-sm text-muted-foreground mb-4">No equipment profiles found</p>
          <NuxtLink to="/profiles/equipment">
            <Button variant="default">
              <Icon name="mdi:plus" class="mr-2 h-4 w-4" />
              Create Equipment Profile
            </Button>
          </NuxtLink>
        </div>

        <div v-else class="space-y-2 max-h-[300px] overflow-y-auto">
          <div
            v-for="equip in profiles"
            :key="equip.id"
            role="button"
            tabindex="0"
            :aria-pressed="selectedId === equip.id"
            class="flex items-center justify-between p-3 rounded-lg border cursor-pointer transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
            :class="selectedId === equip.id ? 'border-primary bg-primary/5' : 'hover:bg-muted/50'"
            @click="emit('select', equip)"
            @keydown.enter.self.prevent="emit('select', equip)"
            @keydown.space.self.prevent="emit('select', equip)"
          >
            <div>
              <p class="font-medium">{{ equip.name }}</p>
              <p class="text-xs text-muted-foreground">
                {{ equip.max_volume ? `holds ${equip.max_volume} L` : 'capacity not set' }} • {{ efficiencyOf(equip) }}
              </p>
            </div>
            <Icon
              v-if="selectedId === equip.id"
              name="mdi:check-circle"
              class="h-5 w-5 text-primary"
            />
          </div>
        </div>

        <div v-if="profiles.length > 0" class="pt-2 border-t">
          <NuxtLink to="/profiles/equipment" class="text-sm text-primary hover:underline flex items-center gap-1">
            <Icon name="mdi:cog" class="h-4 w-4" />
            Manage equipment profiles
          </NuxtLink>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button @click="emit('confirm')" :disabled="!selectedId">
          Confirm Selection
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
