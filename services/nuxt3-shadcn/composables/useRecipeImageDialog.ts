/**
 * The recipe page's image: whether the recipe's own photo is shown or the
 * colour glass, and the dialog that sets it from a URL or an uploaded file.
 *
 * Extracted from pages/recipes/[id]/index.vue with the logic unchanged (#66).
 */
import { computed, ref, watch, type Ref } from 'vue'
import { isOwnPhoto, isRenderableImageUrl } from '~/composables/useRecipeImage'
import type { RecipeDetailToast } from '~/composables/useRecipeStockLinks'
import { PhotoRefused, preparePhoto } from '~/lib/journal/photo'
import { askFirst } from '~/lib/askFirst'
import { tx } from '~/lib/translate'
import type { Recipe } from '~/types/recipe'

/** What `useRecipes().update` answers: the saved recipe, or the error. */
interface RecipeUpdateResult {
  data: Ref<Recipe | null> | null
  error: Ref<string | null>
}

export interface RecipeImageDialogOptions {
  recipe: Ref<Recipe | null>
  update: (id: string, recipeData: Partial<Recipe>) => Promise<RecipeUpdateResult>
  toast?: RecipeDetailToast
}

/** Picture data as it goes in `image_url`; the server makes a file of it. */
const asDataUrl = (picture: ArrayBuffer): Promise<string> =>
  new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(new Blob([picture], { type: 'image/jpeg' }))
  })

export function useRecipeImageDialog(options: RecipeImageDialogOptions) {
  const { recipe, update, toast } = options

  // Image dialog state
  const imageDialogOpen = ref(false)
  const imageUrlInput = ref<string>('')
  const imageSaving = ref(false)

  /** A photo of our own: its address on this server means nothing to a brewer. */
  const ownPhoto = computed(() => isOwnPhoto(recipe.value?.image_url))
  const typedUrl = () => (ownPhoto.value ? '' : recipe.value?.image_url || '')

  // Opened with what is stored: a URL typed and not saved stayed in the box,
  // and the next Save took it (#236).
  watch(imageDialogOpen, (isOpen) => {
    if (isOpen) imageUrlInput.value = typedUrl()
  }, { flush: 'sync' })

  /** The `image_url` that last failed to load in this page, if any.
   *
   * The string test in `hasCustomImage` below cannot know that a pasted `https://` URL has gone dead
   * or that a `/uploads/` file was deleted, so the `<img>` reports a failed load
   * and the colour glass takes over, as on the recipe list. It is keyed on the
   * URL rather than kept as a plain flag so that saving a different image shows
   * it again without a reload, while the same dead URL stays refused: the `<img>`
   * is removed once it fails and is never mounted again for that URL, so there is
   * no retry loop.
   */
  const failedImageUrl = ref<string | null>(null)
  function markImageFailed() {
    failedImageUrl.value = recipe.value?.image_url ?? null
  }

  /** Whether to render the recipe's own photo rather than the colour glass.
   *
   * `!!recipe.image_url` was the whole test, which is why 31 of the 70 recipes
   * here showed a broken image (#382): they carry a Brewfather storage path like
   * `users/<id>/images/recipes/...` that came in with the import, and the files
   * were never copied to this server. `isRenderableImageUrl` decides from the
   * string, so a path that cannot resolve is never put in an `<img src>` and
   * never costs a request or a 404 in the log. Shared with the recipe list so the
   * two cannot drift apart.
   *
   * The column itself is untouched: the Brewfather path stays exactly as stored,
   * so importing those photos later is still possible.
   */
  const hasCustomImage = computed(
    () =>
      isRenderableImageUrl(recipe.value?.image_url) &&
      recipe.value?.image_url !== failedImageUrl.value
  )

  /** The stored value, shown in the image dialog whether or not it can render.
   *
   * The dialog has to show the brewer what is actually in the column -- that is
   * how an unresolvable path gets noticed and replaced -- so "Change" rather than
   * "Add Image" appears whenever there is anything stored at all.
   */
  const hasStoredImageUrl = computed(() => !!recipe.value?.image_url)

  async function saveImageUrl(url: string | null) {
    if (!recipe.value) return
    imageSaving.value = true
    const result = await update(String(recipe.value.id), { image_url: url })
    if (!result.error.value && result.data?.value) {
      recipe.value = result.data.value
      imageUrlInput.value = typedUrl()
      // A refusal is a toast (useApi), and what was typed stays in the box.
      imageDialogOpen.value = false
    }
    imageSaving.value = false
  }

  async function onImageUrlSave() {
    // An empty box beside an uploaded photo is not a wish to lose the photo.
    if (!imageUrlInput.value && ownPhoto.value) imageDialogOpen.value = false
    else await saveImageUrl(imageUrlInput.value || null)
  }

  async function removeImage() {
    // An uploaded photo is gone for good; an address can be typed again.
    if (ownPhoto.value) {
      const sure = await askFirst({
        title: tx('Remove the photo?'),
        description: tx('This cannot be undone.'),
        confirmLabel: tx('Remove Image'),
      })
      if (!sure) return
    }
    await saveImageUrl(null)
  }

  async function onFileSelected(event: Event) {
    const target = event.target as HTMLInputElement
    const file = target.files?.[0]
    if (!file) return
    // The same file can be chosen again, also after a refusal.
    target.value = ''
    // Shrunk here, and without the place it was taken, as in the Tasting
    // Journal (#214): a photo from a phone would take minutes to send.
    imageSaving.value = true
    let dataUrl: string
    try {
      dataUrl = await asDataUrl((await preparePhoto(file)).picture)
    } catch (error) {
      imageSaving.value = false
      toast?.error(
        error instanceof PhotoRefused ? error.message : tx('This photo is damaged or incomplete and could not be read.')
      )
      return
    }
    await saveImageUrl(dataUrl)
  }

  return {
    imageDialogOpen,
    imageUrlInput,
    imageSaving,
    markImageFailed,
    hasCustomImage,
    hasStoredImageUrl,
    ownPhoto,
    onImageUrlSave,
    removeImage,
    onFileSelected,
  }
}
