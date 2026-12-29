<script setup lang="ts">
/**
 * A product's picture on white, as the shops' pictures are made for, or the
 * sign of what it is when no shop has one.
 */
import { computed, ref, watch } from 'vue'
import { useProductImage, type ProductImageSource } from '@/composables/productImage'

const props = defineProps<{ picture: ProductImageSource | null; subcategory?: string | null }>()

const { imageSrc, onImageError } = useProductImage()
const broken = ref(false)
const src = computed(() => (props.picture && !broken.value ? imageSrc(props.picture) : null))
watch(() => props.picture?.id, () => { broken.value = false })

/** Our own copy first, then the shop's picture; when neither loads, the sign. */
const failed = (event: Event) => {
  const img = event.target as HTMLImageElement
  const before = img.src
  if (props.picture) onImageError(event, props.picture)
  if (img.src === before) broken.value = true
}

const SIGNS: Record<string, string> = {
  hops: 'lucide:leaf', malts: 'lucide:wheat', yeast: 'lucide:flask-conical', 'sugars-extracts': 'lucide:candy',
  additives: 'lucide:droplets', 'water-treatment': 'lucide:droplets', 'beer-kits': 'lucide:package-open',
}
const sign = computed(() => SIGNS[props.subcategory ?? ''] ?? 'lucide:package')
</script>

<template>
  <div class="flex shrink-0 items-center justify-center overflow-hidden rounded-lg border" :class="src ? 'bg-white' : 'bg-muted'">
    <img
      v-if="src" :src="src" alt="" loading="lazy" class="h-full w-full object-contain"
      @error="failed">
    <Icon v-else :name="sign" class="h-1/3 w-1/3 text-muted-foreground" aria-hidden="true" />
  </div>
</template>
