<script setup lang="ts">
/**
 * A supplier's scraped products, its recent scrapes, and Quick Scrape /
 * Match All. Extracted from pages/suppliers.vue (#66). Opened from the
 * "Scraped Products" item of a supplier's row or card menu (#591; nothing
 * opened it before). `error` is a refused product list, said here rather than
 * as the page-wide alert that hid the supplier list.
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatSupplierDate, scraperLogStatusClass, scraperLogStatusWord } from '@/composables/supplierPage'
import type { ScraperLog, ScrapingSupplier, SupplierProduct } from '@/composables/useSupplierScraper'
import { useSupplierScraper } from '@/composables/useSupplierScraper'

const open = defineModel<boolean>('open', { default: false })
defineProps<{
  supplier: ScrapingSupplier | null
  products: SupplierProduct[]
  scraperLogs: ScraperLog[]
  scraping: boolean
  matching: boolean
  error?: string | null
}>()
const emit = defineEmits<{
  scrape: [supplier: ScrapingSupplier]
  'match-all': [supplier: ScrapingSupplier]
}>()

const { getMatchStatusColor, getMatchStatusLabel, formatPrice } = useSupplierScraper()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="sm:max-w-[min(56rem,calc(100vw-2rem))] max-h-[80vh] overflow-y-auto">
      <DialogHeader>
        <DialogTitle>
          {{ supplier?.name }} - Products
        </DialogTitle>
        <DialogDescription>
          Scraped products and matching status
        </DialogDescription>
      </DialogHeader>

      <div class="min-w-0 space-y-6">
        <!-- Actions -->
        <div class="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" :disabled="scraping" @click="emit('scrape', supplier!)">
            <Icon
              :name="scraping ? 'lucide:loader-2' : 'lucide:refresh-cw'"
              :class="['w-4 h-4 mr-1', { 'animate-spin': scraping }]" />
            Quick Scrape
          </Button>
          <Button variant="outline" size="sm" :disabled="matching" @click="emit('match-all', supplier!)">
            <Icon
              :name="matching ? 'lucide:loader-2' : 'lucide:link'"
              :class="['w-4 h-4 mr-1', { 'animate-spin': matching }]" />
            Match All
          </Button>
        </div>

        <!-- Recent Logs -->
        <div v-if="scraperLogs.length" class="space-y-2">
          <h4 class="font-medium">Recent Scraping Activity</h4>
          <div class="space-y-1">
            <div
              v-for="log in scraperLogs.slice(0, 3)" :key="log.id"
              :title="log.log_message || undefined"
              class="flex flex-wrap items-center justify-between gap-x-2 text-sm p-2 rounded bg-muted/50">
              <div class="flex items-center gap-2">
                <Badge :class="scraperLogStatusClass(log)" variant="secondary">
                  {{ scraperLogStatusWord(log) }}
                </Badge>
                <span class="text-muted-foreground">
                  {{ formatSupplierDate(log.started_at) }}
                </span>
              </div>
              <div class="text-muted-foreground">
                {{ log.products_found }} found,
                {{ log.products_created }} new,
                {{ log.products_updated }} updated
              </div>
            </div>
          </div>
        </div>

        <!-- A refused product list (#591) -->
        <Alert v-if="error" variant="destructive" data-testid="supplier-products-error">
          <Icon name="lucide:alert-circle" class="w-4 h-4" />
          <AlertTitle>Could not load the products</AlertTitle>
          <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <!-- Products Table -->
        <div v-else-if="products.length" class="border rounded-lg">
          <Table class="phone-rows">
            <TableHeader>
              <TableRow>
                <TableHead>Product</TableHead>
                <TableHead>Category</TableHead>
                <TableHead>Price</TableHead>
                <TableHead class="w-24">Stock</TableHead>
                <TableHead class="w-32">Match Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-for="product in products" :key="product.id">
                <TableCell class="row-name">
                  <div class="flex flex-col">
                    <span class="font-medium">{{ product.name }}</span>
                    <span v-if="product.manufacturer" class="text-sm text-muted-foreground">
                      {{ product.manufacturer }}
                    </span>
                  </div>
                </TableCell>
                <TableCell>
                  <Badge variant="outline">{{ product.category || 'Unknown' }}</Badge>
                </TableCell>
                <TableCell>
                  {{ formatPrice(product.price, product.currency) }}
                </TableCell>
                <TableCell>
                  <Badge :variant="product.in_stock ? 'default' : 'secondary'" class="whitespace-nowrap text-xs">
                    {{ product.in_stock ? 'In Stock' : 'Out' }}
                  </Badge>
                </TableCell>
                <TableCell>
                  <Badge :class="getMatchStatusColor(product.match_status)" variant="secondary">
                    {{ getMatchStatusLabel(product.match_status) }}
                  </Badge>
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </div>

        <div v-else class="text-center py-8 text-muted-foreground">
          No products scraped yet. Click "Quick Scrape" to import products.
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Close</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
