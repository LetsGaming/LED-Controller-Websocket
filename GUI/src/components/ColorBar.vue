<template>
  <span
    class="color-bar"
    :class="{ unknown: !rgb }"
    :style="rgb ? { backgroundColor: cssColor(rgb) } : undefined"
    aria-hidden="true"
  />
</template>

<script setup lang="ts">
import { cssColor } from '../lib/color'
import type { Rgb } from '../types'

defineProps<{ rgb: Rgb | null }>()
</script>

<style scoped>
.color-bar {
  box-sizing: border-box;
  display: block;
  width: 100%;
  height: var(--led-color-bar);
  border: var(--led-stroke) solid var(--led-line);
  border-radius: var(--led-radius-round);
  transition: background-color var(--led-change);
}

.unknown {
  border-style: dashed;
}
</style>
