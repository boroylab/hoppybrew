/**
 * The planning phase from the load on: the mount and the batch watcher, the
 * recipe figures, the style picker, the water card, the ingredient rows, the
 * supplier catalogue and the three order dialogs. Moved out of
 * BatchPlanningPhase.vue (#66) in the order it ran there, right after
 * `usePlanningPhaseBasics`, so every composable is called, and every watcher
 * and the mount hook registered, as before.
 */
import { computed, onMounted, ref, watch } from 'vue'
import type { ConfirmRequest } from '@/components/ConfirmDialog.vue'
import { boilLength } from '@/composables/brewDay'
import { useOpenSheet } from '@/composables/openSheets'
import { useBatchOutbox } from '@/composables/useBatchOutbox'
import { useBatchWaterVolumes } from '@/composables/useBatchWaterVolumes'
import { recipeDisplayAbv } from '@/composables/recipeAbv'
import { useBatchStylePicker, type RecipeStats } from '@/composables/useBatchStylePicker'
import { useBatchIngredientRows, type EditableIngredientKind } from '@/composables/useBatchIngredientRows'
import type { IngredientAmountBase } from '@/composables/batches/types'
import { useBatchIngredientOrders } from '@/composables/useBatchIngredientOrders'
import { useSupplierCatalog } from '@/composables/useSupplierCatalog'
import { useSupplierProducts } from '@/composables/useSupplierProducts'
import { weighedText } from '@/lib/amountText'
import { storedColourToEbc } from '@/lib/colour'
import { beverageHasPlanningCard, isWortBased } from '@/lib/beverageTypes'
import { amountPath, waitingAmounts } from '@/lib/plannedChoices'
import { keptFigures, plannedRecipe } from '@/lib/plannedFigures'
import type { PlanningPhaseEmit, PlanningPhaseProps, usePlanningPhaseBasics } from './basics'
import { tx } from '@/lib/translate'
import { fromServer } from '@/lib/translateServer'

const rounded = (value: number | null | undefined, digits: number) =>
  value == null ? null : Number(value.toFixed(digits))

/**
 * The planned figures of a beer: what somebody typed on the recipe, else its
 * estimates, else null. A missing one was once filled in with an IPA's, which
 * the page then compared and pitched yeast for (#229). A 0 is a figure, but
 * for a gravity: that starts at 1.
 */
export const wortRecipeStats = (recipe: PlanningPhaseProps['batch']['recipe']): RecipeStats => ({
  abv: rounded(recipeDisplayAbv(recipe), 2),
  ibu: rounded(recipe?.ibu, 1),
  og: recipe?.og || recipe?.est_og || null,
  fg: recipe?.fg || recipe?.est_fg || null,
  // EBC, like the style range it is drawn against (`color_*_ebc`). The
  // recipe's `est_color` is SRM, so it is converted (#427).
  // Not rounded: the card shows it in the brewer's own unit (#412).
  color: storedColourToEbc(recipe?.est_color ?? recipe?.srm),
})

export function usePlanningPhaseIngredients(
  props: PlanningPhaseProps,
  emit: PlanningPhaseEmit,
  basics: ReturnType<typeof usePlanningPhaseBasics>,
  /** Puts a question in the phase's own ConfirmDialog. */
  ask: (question: ConfirmRequest) => Promise<boolean>
) {
  const {
    inventoryLedger, buildUrl, saveIngredientAmount, toast, saveInOrder, canEdit, changedSince, rows,
    targetBatchSize, scaleFactor, selectedEquipment, equipmentMissing, equipmentDialogOpen, equipmentProfiles,
    fetchEquipmentProfiles, fetchMashProfiles, fetchFermentationProfiles,
    restoreMashSelection, restoreFermentationSelection,
  } = basics

  const { unsaved, change: keepForLater, send: sendKept } = useBatchOutbox()

  // Equipment fetching, selection and restore moved into
  // `useBatchEquipmentSelection`; see the wiring above.

  // Reload the choices if the dialog is opened before the list has arrived --
  // e.g. the first fetch failed. `useBatchEquipmentSelection` owns the rest.
  watch(equipmentDialogOpen, (open) => {
    if (open && equipmentProfiles.value.length === 0) {
      fetchEquipmentProfiles()
    }
  })

  onMounted(async () => {
    fetchStyles()
    // The equipment and the mash lists are for the cards that show them: a
    // drink with no equipment or mash card (a cider) asks for neither.
    const type = props.batch?.beverage_type
    if (beverageHasPlanningCard(type, 'equipment')) fetchEquipmentProfiles()
    if (beverageHasPlanningCard(type, 'mashProfile')) fetchMashProfiles()
    fetchFermentationProfiles()

    // Show the batch's own selections.
    if (beverageHasPlanningCard(type, 'mashProfile')) restoreMashSelection()
    restoreFermentationSelection()

    await fetchStockSnapshot()
    hydrateRowsFromBatch()
  })

  function hydrateRowsFromBatch() {
    hydrateFermentablesFromBatch()
    hydrateHopsFromBatch()
    hydrateMiscsFromBatch()
    applySourcingFromBatch()
  }

  watch(
    // Include ingredient counts so adding a batch ingredient (which doesn't bump
    // batches.updated_at) still re-hydrates the planning lists. #66
    () => [
      props.batch?.id,
      props.batch?.updated_at,
      props.batch?.inventory_miscs?.length,
      props.batch?.inventory_fermentables?.length,
      props.batch?.inventory_hops?.length,
      // An amount kept for later was sent, or refused and is the saved one again.
      waitingAmounts(unsaved(props.batch?.id)),
    ],
    async () => {
      // The rows first, in the same tick as the batch changed (#604). A scale's
      // answer sets the size and the amounts together; waiting for the stock
      // request before reading the rows showed the old amounts beside the new
      // size until it came back. The stock figures follow.
      hydrateRowsFromBatch()
        await fetchStockSnapshot()
      applySourcingFromBatch()
    }
  )


  // Recipe calculated stats
  //
  // A drink not made from wort (a cider) has no bitterness and no colour, and
  // its recipe's gravities are the must estimate, which the batch carries as
  // the plan of its as-brewed figures (`modules/as_brewed.py`). Those are
  // read here; nothing is made up for a figure the plan does not have.
  const plannedFigure = (key: string) =>
    props.batch.as_brewed?.figures?.find((figure) => figure.key === key)?.planned ?? null
  const recipeStats = computed<RecipeStats>(() => isWortBased(props.batch.beverage_type) ? wortRecipeStats(plannedRecipe(props.batch)) : ({
    abv: props.batch.recipe?.abv ?? plannedFigure('abv'),
    ibu: null,
    og: props.batch.recipe?.og || plannedFigure('og'),
    fg: props.batch.recipe?.fg || plannedFigure('fg'),
    color: null,
  }))
  // A typed or imported figure that stays although the malt is another (#298), and
  // what the ABV does with sugar that goes in after the boil (#453).
  const recipeStatsNote = computed(() => {
    const abvNote = plannedRecipe(props.batch)?.abv_note
    return [keptFigures(props.batch), abvNote && fromServer(abvNote)].filter(Boolean).join(' ') || null
  })

  // The style the batch is compared against (#20) and the picker's shared
  // state, in `useBatchStylePicker` (#66); the picker's own search, preview and
  // keyboard state live in StylePickerDialog.vue. Called here, where the code
  // used to sit, so its recipe-stats watcher keeps its place in the order.
  const {
    styleDialogOpen,
    allStyles,
    guidelineSources,
    activeSourceIds,
    loadingStyles,
    selectedStyle,
    pickedStyle,
    styleGuide,
    fetchStyles,
    openStyleSelector,
    selectStyle,
    confirmStyleSelection,
    toggleSource,
  } = useBatchStylePicker(
    computed(() => props.batch),
    recipeStats,
    (payload) => emit('update-batch', payload),
    buildUrl,
    () => props.batch.beverage_type
  )

  // Bar position helpers for style guide visualization
  // Style-comparison bar geometry moved into BatchStyleComparisonCard.vue (#66).

  /**
   * How long this batch boils, in minutes.
   *
   * It used to be read off the equipment profile, which is what #451 removed:
   * a boil time is a property of the recipe, and `equipment.boil_time` matched
   * the owning recipe's in every row checked anyway -- it was a copy. The
   * batch's own frozen recipe copy is the right source. Without one an hour is
   * counted, and the Water card says so.
   */
  const boil = computed(() => boilLength(props.batch?.recipe?.boil_time ?? props.batch?.boil_time))
  const equipmentBoilTime = computed(() => boil.value.minutes)
  const boilAssumed = computed(() => boil.value.assumed)

  // The Water card's figures (#22), in `useBatchWaterVolumes` (#66). The grain
  // weight is read lazily because `mashedWeight` is declared below. A size box
  // being emptied means the saved size, as it does for the amounts.
  const waterBatchSize = computed(
    () => [targetBatchSize.value, props.batch?.batch_size].map(Number).find((size) => size > 0) ?? null
  )
  const {
    waterLossParams,
    lossSources,
    waterValues,
    waterNote: waterFigures,
    estimatedFinalVolume,
    saveWater,
    resetWater,
  } = useBatchWaterVolumes({
    mashedGrainKg: () => mashedWeight.value,
    boilTime: equipmentBoilTime,
    batchSize: waterBatchSize,
    equipment: selectedEquipment,
    equipmentMissing: () => equipmentMissing.value,
    batch: () => props.batch,
    save: (plan) => { if (canEdit()) emit('update-batch', { water_plan: plan }) },
  })
  const waterNote = computed(() => ({
    ...waterFigures.value,
    saved: waterFigures.value.saved && !('water_plan' in unsaved(props.batch.id)),
  }))

  // An amount changed here and on another device, or typed for the size the
  // batch had before (#307): the page shows the newer figures, and asks. It
  // does not follow the batch into another phase while the question is open.
  const asking = ref(false)
  useOpenSheet(() => asking.value)

  /** Save one amount. As `IngredientAmountSaves.save`. */
  async function saveAmount(
    batchId: string, kind: EditableIngredientKind, ingredientId: number, amount: number, base: IngredientAmountBase
  ): Promise<string | null> {
    // Without a connection it is kept on this device, as the choices of the
    // plan are, and sent when there is one. So is what follows on it.
    const path = amountPath(kind, ingredientId)
    const keep = () => {
      keepForLater(batchId, { [path]: { to: amount, from: { ...base } } })
      sendKept(batchId)
      return null
    }
    if (path in unsaved(batchId)) return keep()
    const { error, unanswered } = await saveIngredientAmount(batchId, kind, ingredientId, amount, base)
    if (unanswered) return keep()
    if (!error) {
      base.amount = amount
      return null
    }
    const refusal = tx('The amount was not saved: {0}', [error])
    const replanned = await changedSince(base)
    const { id, status, batch_size } = props.batch
    const row = props.batch[`inventory_${kind}`]?.find((one) => Number(one.id) === ingredientId)
    // A brew day that has started is not changed from the plan.
    if (id !== batchId || !row || status !== base.status) return refusal
    const now = row.amount ?? null
    if (!replanned && now === base.amount) return refusal

    const [mine, theirs, before] = [amount, now, base.amount].map((one) => one === null ? '–' : weighedText(kind, one))
    asking.value = true
    try {
      const sure = await ask({
        title: replanned
          ? tx('This batch was scaled on another device')
          : tx('{0} was changed on another device too', [row.name]),
        description: replanned
          ? tx('It is {0} L now, and was {1} L when you typed. {2} is {3} at the new size.', [batch_size, base.batch_size, row.name, theirs])
          : tx('It is {0} now, and was {1} when you typed.', [theirs, before]),
        confirmLabel: tx('Save {0}', [mine]),
        cancelLabel: tx('Keep {0}', [theirs]),
        destructive: false,
      })
      if (!sure) return ''
    } finally {
      asking.value = false
    }
    Object.assign(base, { status, batch_size, amount: now })
    return saveAmount(batchId, kind, ingredientId, amount, base)
  }

  // The ingredient rows (#23, #24) -- hydration, stock snapshot, shopping-list
  // state, boil schedule -- live in `useBatchIngredientRows` (#66); this file
  // still decides when to (re)hydrate.
  const {
    fermentablesData,
    hopsData,
    miscsData,
    fermentablesWeight,
    mashedWeight,
    fermentablesNeedShopping,
    fermentablesOnOrder,
    hopsWeight,
    hopsOnOrderCount,
    waterMiscs,
    regularMiscs,
    boilScheduleGroups,
    boilScheduleBefore,
    fetchStockSnapshot,
    hydrateFermentablesFromBatch,
    hydrateHopsFromBatch,
    hydrateMiscsFromBatch,
    applySourcingFromBatch,
    refreshStock,
    linkSupplierProduct,
    unlinkSupplierProduct,
    chooseStock,
    onFermentableAmountChange,
    onHopAmountChange,
    commitFermentableAmount,
    commitHopAmount,
    scaledHere,
    quickMarkOrdered,
    quickUnmarkOrdered,
    commitFermentableOrderAmount,
    removeFromShoppingList,
    removeHopFromShoppingList,
    removeMiscFromShoppingList,
  } = useBatchIngredientRows(computed(() => props.batch), scaleFactor, inventoryLedger, {
    save: (kind, ingredientId, amount, base) => {
      const batchId = props.batch.id
      return saveInOrder(() => saveAmount(batchId, kind, ingredientId, amount, base))
    },
    canEdit,
    toast,
  })

  rows.scaledHere = scaledHere

  // The batch took something from stock, or put it back.
  watch(() => props.stockRevision, () => refreshStock())

  // The product just ordered for an ingredient. The order stands whether or
  // not the link was saved, so a failure is silent; the pairing dialog and the
  // list on brew day can still make it.
  const { setIngredientSourcing } = useSupplierProducts()
  async function linkOrdered(type: string, name: string, productId: number) {
    try {
      await setIngredientSourcing(props.batch.id, {
        ingredient_type: type,
        ingredient_name: name,
        supplier_product_id: productId,
      })
      await linkSupplierProduct(type, name, productId)
    } catch {
      // As above.
    }
  }

  // The supplier catalogue and the three "Add to Shopping List" dialogs (#66).
  const supplierCatalog = useSupplierCatalog(buildUrl)
  const orders = useBatchIngredientOrders(
    computed(() => props.batch),
    { fermentablesData, hopsData, miscsData },
    supplierCatalog,
    inventoryLedger,
    toast,
    linkOrdered
  )
  const { addSingleFermentableToShoppingList, openHopOrderDialog, openMiscOrderDialog } = orders

  return {
    recipeStats, recipeStatsNote, equipmentBoilTime, boilAssumed,
    styleDialogOpen, allStyles, guidelineSources, activeSourceIds, loadingStyles, selectedStyle, pickedStyle,
    styleGuide, openStyleSelector, selectStyle, confirmStyleSelection, toggleSource,
    waterLossParams, lossSources, waterValues, waterNote, estimatedFinalVolume, saveWater, resetWater,
    fermentablesData, hopsData, miscsData, fermentablesWeight, fermentablesNeedShopping,
    fermentablesOnOrder, hopsWeight, hopsOnOrderCount, waterMiscs, regularMiscs,
    boilScheduleGroups, boilScheduleBefore, linkSupplierProduct, unlinkSupplierProduct, chooseStock,
    onFermentableAmountChange, onHopAmountChange, commitFermentableAmount, commitHopAmount,
    quickMarkOrdered, quickUnmarkOrdered, commitFermentableOrderAmount,
    removeFromShoppingList, removeHopFromShoppingList, removeMiscFromShoppingList,
    supplierCatalog, orders,
    addSingleFermentableToShoppingList, openHopOrderDialog, openMiscOrderDialog,
  }
}
