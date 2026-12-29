<template>
  <div class="grid items-start lg:flex">
    <Sidebar />
    <!-- min-w-0 is essential: without it this flex/grid item defaults to
         min-width:auto and grows to its widest child (e.g. a data table),
         dragging the whole page past the viewport and defeating the inner
         overflow-x-auto wrappers. See #300.
         overflow-x-clip is a belt-and-braces guard so a stray wide element on
         any page can never make the *page* scroll sideways on mobile — wide
         content (tables, charts) scrolls inside its own overflow-x-auto wrapper,
         which sits within this pane and is unaffected. `clip` (not `hidden`)
         avoids forcing an overflow-y scroll context.
         `break-words`: a name in one piece breaks onto the next line instead of
         being cut off here (#468).
         While the AI chat is open beside it (26rem wide, fixed), a wide enough
         screen makes room for it instead of having it cover the page. -->
    <div class="p-ha-md w-full min-w-0 overflow-x-clip break-words" :class="{ 'xl:pr-[27.5rem]': aiOpen }">
      <Alert v-if="readOnly && isWritePage(route.path)" data-testid="page-for-brewers">
        <AlertTitle>This page is for brewers</AlertTitle>
        <AlertDescription>
          Your account can only read, so there is nothing to fill in here.
        </AlertDescription>
      </Alert>
      <slot v-else />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { useAiChat } from '@/composables/useAiChat'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { isWritePage } from '@/lib/writePages'

const { open: aiOpen } = useAiChat()
const { readOnly } = useCurrentUser()
const route = useRoute()
</script>
