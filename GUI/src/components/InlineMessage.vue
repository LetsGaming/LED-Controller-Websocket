<template>
  <div class="message">
    <p role="alert">{{ text }}</p>
    <button v-if="retry" type="button" class="led-button" @click="emit('retry')">{{ strings.retry }}</button>
  </div>
</template>

<script setup lang="ts">
import { strings } from '../strings'

defineProps<{ text: string; retry?: boolean }>()
const emit = defineEmits<{ retry: [] }>()
</script>

<style scoped>
.message {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--led-space-2);
}

p {
  max-width: var(--led-measure);
  margin: 0;
  color: var(--led-danger);
  font: var(--led-weight) var(--led-font-body) / var(--led-line-height) var(--led-font);
}
</style>
