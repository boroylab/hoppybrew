/**
 * One pot has one efficiency (#310): its card said "Est. Efficiency 72.8%"
 * and the list to choose it from "70% eff", both made up.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import PlanningCard from '@/components/batch/EquipmentProfileCard.vue'
import EquipmentSelectDialog from '@/components/batch/planning/EquipmentSelectDialog.vue'
import ProfileCard from '@/components/profiles/equipment/EquipmentProfileCard.vue'
import type { EquipmentProfileRow } from '@/composables/equipmentProfilePage'
import type { EquipmentProfileSummary } from '@/composables/useBatchEquipmentSelection'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Dialog: slot, DialogContent: slot, DialogHeader: slot, DialogTitle: slot, DialogDescription: slot,
  DialogFooter: slot, NuxtLink: slot, Icon: true,
}
const POT = { id: 7, name: 'Kettle', max_volume: 40, trub_chiller_loss: 1.3, mash_tun_loss: 2.5, evap_rate: 8 }
const measured = { brewhouse_efficiency_pct: { mean: 74.2, brews: 2 } }

function everywhere(more: Record<string, unknown>) {
  const pot = { ...POT, ...more }
  const list = mount(EquipmentSelectDialog, {
    props: {
      open: true, loading: false, selectedId: null,
      profiles: [{ ...pot, id: '7' } as unknown as EquipmentProfileSummary],
    },
    global: { stubs },
  })
  return {
    profile: mount(ProfileCard, {
      props: { equipmentItem: pot as unknown as EquipmentProfileRow }, global: { stubs },
    }).get('[data-testid="equipment-efficiency"]').text(),
    list: list.text(),
    planning: mount(PlanningCard, { props: { equipment: pot }, global: { stubs } }).text(),
  }
}

describe('the efficiency of one pot', () => {
  it('is the measured one in all three places', () => {
    const { profile, list, planning } = everywhere({ brewhouse_efficiency: 80, measured_from_brews: measured })
    expect(profile).toMatch(/^74\.2%\s*measured over 2 brews$/)
    expect(list).toContain('holds 40 L • 74.2% efficiency')
    expect(planning).toContain('74.2%')
  })

  it('is what the profile says while nothing is measured', () => {
    const { profile, list, planning } = everywhere({ brewhouse_efficiency: 80 })
    expect(profile).toMatch(/^80%\s*from profile$/)
    expect(list).toContain('80% efficiency')
    expect(planning).toContain('80%')
  })

  it('is not made up when it is not known', () => {
    const { profile, list, planning } = everywhere({})
    expect(profile).toBe('Not set')
    expect(list).toContain('efficiency not set')
    expect(planning).not.toMatch(/7[0-9](\.\d)?%/)
  })
})
