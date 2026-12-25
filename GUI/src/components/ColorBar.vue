<template>
  <span class="color-bar" :class="{ unknown: !rgb }">
    <span v-if="rgb" class="fill" :style="{ backgroundColor: cssColor(rgb) }" aria-hidden="true" />
    <span v-if="rgb && label" class="led-visually-hidden">{{ label }}</span>
  </span>
</template>

<script setup lang="ts">
import { cssColor } from '../lib/color'
import type { Rgb } from '../types'

defineProps<{ rgb: Rgb | null; label?: string }>()
</script>

<style scoped>
.color-bar {
  box-sizing: border-box;
  display: block;
  width: 100%;
  height: var(--led-color-bar);
  border: var(--led-stroke) solid var(--led-line);
  border-radius: var(--led-radius-round);
  overflow: hidden;
}

.fill {
  display: block;
  height: 100%;
  transition: background-color var(--led-change);
}

.unknown {
  border-style: dashed;
}
</style>
