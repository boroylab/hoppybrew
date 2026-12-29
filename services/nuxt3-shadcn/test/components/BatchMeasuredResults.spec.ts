/**
 * The results of an imported batch follow what was corrected since: OG, FG and
 * ABV did, while the attenuation, the efficiency, the gravity before the boil
 * and the size stayed those of the file, beside the new ones.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import BatchMeasuredResults from '@/components/batch/BatchMeasuredResults.vue'
import type { Batch } from '@/composables/useBatches'

/** 1.050 to 1.010, 20 L and 75 % in the file. */
const IMPORTED = {
  id: 1,
  status: 'completed',
  brewfather_data: {
    measured: {
      measuredOg: 1.05, measuredFg: 1.01, measuredAttenuation: 80, measuredEfficiency: 75,
      measuredPreBoilGravity: 1.042, measuredBatchSize: 20,
    },
  },
}

const tiles = (batch: Record<string, unknown>) =>
  mount(BatchMeasuredResults, {
    props: { batch: batch as unknown as Batch },
    global: { stubs: { BatchBrewVolumes: true } },
  }).text()

describe('the results of an imported batch', () => {
  it('shows what the brewer corrected, in every tile', () => {
    // FG 1.014 instead: (50 - 14) / 50 = 72 %. 19 L instead of 20: 75 x 19 / 20 = 71.3 %.
    const text = tiles({
      ...IMPORTED,
      measured_og: 1.05, measured_fg: 1.014, measured_abv: 4.725, pre_boil_gravity: 1.044, fermenter_volume_l: 19,
      as_brewed: {
        basis: null,
        figures: [{ key: 'attenuation', label: 'Apparent attenuation', unit: '%', value: 72, planned: 80, status: 'measured', note: null }],
      },
      brew_losses: { brewhouse_efficiency: { status: 'recorded', pct: 71.3, implausible_pct: null, missing: [], basis: 'og_fermenter' } },
    })
    for (const now of ['1.014', '72 %', '71.3%', '1.044', '19.0 L']) expect(text).toContain(now)
    for (const then of ['80.0%', '75.0%', '1.042', '20.0 L']) expect(text).not.toContain(then)
  })

  it('shows the figures of the file where the batch has none', () => {
    const text = tiles(IMPORTED)
    for (const figure of ['1.050', '1.010', '80.0%', '75.0%', '1.042', '20.0 L']) expect(text).toContain(figure)
  })
})
