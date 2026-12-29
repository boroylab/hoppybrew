/** The recipe page says the amount there is, and none where there is none. */
import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import MiscsBlock from '@/components/recipe/MiscsBlock.vue'
import YeastBlock from '@/components/recipe/YeastBlock.vue'

const stubs = { Icon: true, NuxtLink: true, IngredientLinkDialog: true, YeastPitchCalculator: true, RecipeIngredientRowActions: true }
const text = (block: unknown, props: object) =>
  mount(block as any, { props, global: { stubs, components: { Badge, Button } } }).text()

it.each([
  [{ amount: 0.5, amount_is_weight: false }, '0.5 pkg', '0.50 g'],
  [{ amount: 2, amount_is_weight: false }, '2 pkg', ' g'],
  [{ amount: 11.5, amount_is_weight: true }, '11.50 g', 'pkg'],
  [{}, '—', '1 pkg'],
])('yeast %j reads "%s"', (row, shown, wrong) => {
  const page = text(YeastBlock, { yeasts: [{ id: 1, name: 'Y', ...row }] })
  expect(page).toContain(shown)
  expect(page).not.toContain(wrong)
})

it.each([
  [{ amount: 0.5, unit: 'ml' }, '0.5 ml', '1 ml'],
  [{ amount: 0.04, unit: 'g' }, '0.04 g', '0.0 g'],
  [{}, 'M—', ' ml'],
])('an addition %j reads "%s"', (row, shown, wrong) => {
  const page = text(MiscsBlock, { miscs: [{ id: 1, name: 'M', ...row }] })
  expect(page).toContain(shown)
  expect(page).not.toContain(wrong)
})
