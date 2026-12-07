<template>
  <div class="switch" role="group" :aria-label="strings.mode">
    <button
      v-for="mode in modes"
      :key="mode.value"
      type="button"
      class="led-button segment"
      :aria-pressed="modelValue === mode.value"
      @click="emit('update:modelValue', mode.value)"
    >
      {{ mode.label }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { strings } from '../strings'

type Mode = 'color' | 'effects'

defineProps<{ modelValue: Mode }>()
const emit = defineEmits<{ 'update:modelValue': [mode: Mode] }>()

const modes: { value: Mode; label: string }[] = [
  { value: 'color', label: strings.color },
  { value: 'effects', label: strings.effects },
]
</script>

<style scoped>
.switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--led-space-1);
  padding: var(--led-space-1);
  border-radius: var(--led-radius-control);
  background: var(--led-sunk);
}

.segment {
  border: 0;
}

.segment[aria-pressed='true'] {
  background: var(--led-fill);
  color: var(--led-on-fill);
  font-weight: var(--led-weight-strong);
}
</style>
