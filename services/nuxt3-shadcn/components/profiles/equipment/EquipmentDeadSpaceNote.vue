<script setup lang="ts">
/**
 * The one sentence about a dead space a profile has noted (#310). It can be
 * water that reaches the kettle or water that is lost, so it is not counted.
 */
import { computed } from 'vue'
import { equipmentNotedDeadSpace, type EquipmentProfileRow } from '@/composables/equipmentProfilePage'

const props = defineProps<{ equipment: Partial<EquipmentProfileRow> }>()
const litres = computed(() => equipmentNotedDeadSpace(props.equipment))
</script>

<template>
  <p v-if="litres" class="text-xs text-muted-foreground" data-testid="dead-space-note">
    Dead space {{ litres }} L is noted. It is not added to the water: fill in "Water left behind in the mash tun" if it stays behind.
  </p>
</template>
