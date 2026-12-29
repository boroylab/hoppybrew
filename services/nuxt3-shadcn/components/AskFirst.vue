<script setup lang="ts">
/** The one dialog behind `askFirst` (lib/askFirst.ts). Once, in app.vue. */
import { onBeforeUnmount, ref } from 'vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { answerQuestions } from '@/lib/askFirst'

const dialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)
onBeforeUnmount(answerQuestions((question) => dialog.value?.ask(question) ?? false))
</script>

<template>
  <ConfirmDialog ref="dialog" />
</template>
