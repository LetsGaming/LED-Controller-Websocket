<template>
  <span class="color-bar" :class="{ unknown: !rgb && !off, off }">
    <span v-if="off" class="line" aria-hidden="true">
      <span v-if="rgb" class="tint" :style="{ backgroundColor: cssColor(rgb) }" />
    </span>
    <template v-else-if="rgb">
      <span class="fill" :style="{ backgroundColor: cssColor(rgb) }" aria-hidden="true" />
      <span v-if="label" class="led-visually-hidden">{{ label }}</span>
    </template>
  </span>
</template>

<script setup lang="ts">
import { cssColor } from '../lib/color'
import type { Rgb } from '../types'

// `off` draws the strip as an unlit line, tinted with the color it will have when it turns on.
defineProps<{ rgb: Rgb | null; label?: string; off?: boolean }>()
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

/* A shape of its own: an empty bar would look like white on a light page. */
.off {
  display: flex;
  align-items: center;
  border-color: transparent;
  border-radius: 0;
}

.line {
  display: block;
  width: 100%;
  height: calc(var(--led-stroke-strong) * 2);
  border-radius: var(--led-radius-round);
  background: var(--led-line);
  overflow: hidden;
}

.tint {
  display: block;
  height: 100%;
  opacity: var(--led-disabled-opacity);
}
</style>
