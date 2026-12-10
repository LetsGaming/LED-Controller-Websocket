<template>
  <input ref="input" type="time" class="time" :aria-label="label" :disabled="disabled" @blur="show" @change="send" />
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

const props = defineProps<{ label: string; value: string; disabled?: boolean }>()
const emit = defineEmits<{ commit: [value: string] }>()

const input = ref<HTMLInputElement>()

// Not a :value binding: that would overwrite the field while the user types.
function show(): void {
  input.value!.value = props.value
}

function send(): void {
  // An unfinished time reads as empty.
  if (input.value!.value) emit('commit', input.value!.value)
}

onMounted(show)
watch(
  () => props.value,
  () => {
    if (document.activeElement !== input.value) show()
  },
)
</script>

<style scoped>
.time {
  box-sizing: border-box;
  min-height: var(--led-target);
  padding: var(--led-space-2) var(--led-space-3);
  border: var(--led-stroke) solid var(--led-line);
  border-radius: var(--led-radius-control);
  background: transparent;
  color: var(--led-text);
  font: inherit;
}

.time:focus-visible {
  outline: var(--led-stroke-strong) solid var(--led-focus);
  outline-offset: var(--led-stroke-strong);
}
</style>
