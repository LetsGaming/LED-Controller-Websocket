<template>
  <input
    ref="input"
    type="time"
    class="time"
    :aria-label="label"
    :disabled="disabled"
    @input="editing = true"
    @change="schedule"
    @blur="finish"
    @keydown.enter="finish"
  />
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

// A desktop browser reports each typed part as a change. A phone picker reports one, and keeps the focus.
const SEND_DELAY_MS = 1000

const props = defineProps<{ label: string; value: string; disabled?: boolean }>()
const emit = defineEmits<{ commit: [value: string] }>()

const input = ref<HTMLInputElement>()
const editing = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined

// Not a :value binding: that would overwrite the field while the user types.
function show(): void {
  input.value!.value = props.value
}

function send(): void {
  clearTimeout(timer)
  timer = undefined
  editing.value = false
  emit('commit', input.value!.value)
}

function schedule(): void {
  clearTimeout(timer)
  // An unfinished time reads as empty.
  timer = input.value!.value ? setTimeout(send, SEND_DELAY_MS) : undefined
}

function finish(): void {
  if (timer) return send()
  editing.value = false
  show()
}

onMounted(show)
onBeforeUnmount(() => clearTimeout(timer))
watch(
  () => props.value,
  () => {
    if (!editing.value) show()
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
