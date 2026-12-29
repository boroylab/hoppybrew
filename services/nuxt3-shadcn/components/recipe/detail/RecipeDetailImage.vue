<script setup lang="ts">
/**
 * The recipe's picture -- its own photo, or the colour glass -- and the
 * dialog that sets it from a URL or a file. Extracted from
 * pages/recipes/[id]/index.vue (#66); the state and the save are in
 * useRecipeImageDialog on the page.
 */
import { ref } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { recipeDetailSrmColor } from '@/composables/recipeDetail'
import { recipeThumbSrc } from '@/composables/useRecipeImage'
import type { Recipe } from '@/types/recipe'

const open = defineModel<boolean>('open', { default: false })
const imageUrl = defineModel<string>('imageUrl', { required: true })
defineProps<{
  recipe: Recipe
  /** The recipe's own photo can be shown (a renderable URL that has not failed). */
  hasCustomImage: boolean
  /** Something is stored in `image_url`, renderable or not. */
  hasStoredImageUrl: boolean
  /** It was uploaded here, so there is no address to show. */
  ownPhoto?: boolean
  isSnapshot: boolean
  /** May this user change the recipe? Not a viewer (#638). */
  canWrite: boolean
  imageSaving: boolean
}>()
const large = ref(false)
const emit = defineEmits<{
  'image-error': []
  'file-selected': [event: Event]
  remove: []
  save: []
}>()
</script>

<template>
  <div class="flex flex-col items-center gap-2">
    <div
      class="w-24 h-24 rounded-lg bg-muted flex items-center justify-center overflow-hidden border border-border">
      <!-- Only a URL that can actually resolve reaches `src`, so a
           recipe with a Brewfather path shows the colour glass instead
           of a broken image and asks for nothing (#382). A URL that
           looked fine but fails to load falls back the same way. -->
      <button
        v-if="hasCustomImage" type="button" class="h-full w-full" aria-label="Show the photo large"
        data-testid="recipe-image-large" @click="large = true">
        <img
          :src="recipeThumbSrc(recipe.image_url)" alt="Recipe image" class="w-full h-full object-cover"
          loading="lazy" @error="emit('image-error')" />
      </button>
      <!-- The recipe page's one colour (`recipeDetailSrmColor`): grey until
           the recipe has a colour, rather than a placeholder amber. -->
      <BeerGlass
        v-else :fill-color="recipeDetailSrmColor(recipe.est_color ?? recipe.color)" :size="80"
        data-testid="recipe-image-glass" />
    </div>

    <!-- Image Edit Button (small); a snapshot's image is part of the
         record (#552), and a viewer changes nothing (#638) -->
    <Dialog v-if="!isSnapshot && canWrite" v-model:open="open">
      <DialogTrigger as-child>
        <Button variant="ghost" size="sm" class="text-xs" data-testid="recipe-image-action">
          <Icon name="lucide:camera" class="h-3 w-3 mr-1" />
          {{ hasStoredImageUrl ? 'Change' : 'Add Image' }}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Recipe Image</DialogTitle>
          <DialogDescription>
            {{
              ownPhoto
                ? 'The recipe has the photo you uploaded. Upload another, or type the address of one.'
                : 'Upload an image or provide a URL. Leave empty to use automatic beer color icon.'
            }}
          </DialogDescription>
        </DialogHeader>
        <div class="space-y-4 py-4">
          <div class="space-y-2">
            <Label for="recipe-image-url">Image URL</Label>
            <Input id="recipe-image-url" v-model="imageUrl" placeholder="https://example.com/image.jpg" />
          </div>
          <div class="text-center text-sm text-muted-foreground">or</div>
          <Button variant="outline" as="label" class="w-full">
            <input type="file" accept="image/*" class="hidden" @change="emit('file-selected', $event)" />
            <Icon name="lucide:upload" class="h-4 w-4 mr-2" />
            Upload from device
          </Button>
        </div>
        <DialogFooter>
          <Button v-if="hasStoredImageUrl" variant="outline" @click="emit('remove')">
            Remove Image
          </Button>
          <Button :disabled="imageSaving" @click="emit('save')">
            <Icon v-if="imageSaving" name="lucide:loader-2" class="h-4 w-4 mr-2 animate-spin" />
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <Dialog v-if="hasCustomImage" v-model:open="large">
      <DialogContent class="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{{ recipe.name }}</DialogTitle>
        </DialogHeader>
        <img :src="recipe.image_url" alt="Recipe image" class="mx-auto max-h-[75dvh] max-w-full rounded-md object-contain">
      </DialogContent>
    </Dialog>
  </div>
</template>
