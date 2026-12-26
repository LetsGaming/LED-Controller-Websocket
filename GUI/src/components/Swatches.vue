<template>
  <div class="swatches">
    <div class="grid">
      <button
        v-for="swatch in SWATCHES"
        :key="swatch.label"
        type="button"
        class="led-button swatch"
        :aria-label="swatch.label"
        :aria-pressed="isSelected(swatch.rgb)"
        :disabled="disabled"
        @click="emit('pick', [...swatch.rgb])"
      >
        <span class="dot" :style="{ backgroundColor: cssColor(swatch.rgb) }">
          <span v-if="isSelected(swatch.rgb)" class="check">
            <ion-icon :icon="checkmark" aria-hidden="true" />
          </span>
        </span>
      </button>
    </div>
    <button type="button" class="led-button" :aria-expanded="open" :disabled="disabled" @click="open = !open">
      {{ strings.customColor }}
    </button>
    <template v-if="open">
      <label class="led-field">
        {{ strings.hue }}
        <input
          type="range"
          class="led-range"
          min="0"
          :max="HUE_MAX"
          :value="hue ?? 0"
          :style="rangeFill(hue, 0, HUE_MAX)"
          :disabled="disabled"
          v-on="hueListeners"
        />
      </label>
      <label class="led-field">
        {{ strings.saturation }}
        <input
          type="range"
          class="led-range"
          min="0"
          max="100"
          :value="saturation ?? 0"
          :style="rangeFill(saturation, 0, 100)"
          :disabled="disabled"
          v-on="saturationListeners"
        />
      </label>
      <ColorBar :rgb="custom" />
    </template>
  </div>
</template>

<script setup lang="ts">
import { IonIcon } from '@ionic/vue'
import { checkmark } from 'ionicons/icons'
import { computed, ref, watch } from 'vue'
import { cssColor, hsToRgb, rgbToHs, sameColor } from '../lib/color'
import { SWATCHES } from '../lib/palette'
import { rangeFill, useRange } from '../lib/useRange'
import { strings } from '../strings'
import type { Rgb } from '../types'
import ColorBar from './ColorBar.vue'

const HUE_MAX = 359

const props = defineProps<{ rgb: Rgb | null; disabled?: boolean; revision?: number }>()
const emit = defineEmits<{ pick: [rgb: Rgb] }>()

const open = ref(false)
const reported = () => (props.rgb ? rgbToHs(props.rgb) : { h: 0, s: 1 })
const chosen = ref(reported())
const picked = ref(false)

// A new revision drops a choice that the strip did not accept.
watch(
  () => props.revision,
  () => {
    chosen.value = reported()
    picked.value = false
  },
)

// A grey has no hue of its own: keep the chosen one while it still gives the reported color.
watch(
  () => props.rgb,
  (rgb) => {
    if (rgb && !sameColor(hsToRgb(chosen.value.h, chosen.value.s), rgb)) chosen.value = rgbToHs(rgb)
    if (!rgb) picked.value = false
  },
)

const choose = (h: number, s: number) => {
  chosen.value = { h, s }
  picked.value = true
  emit('pick', hsToRgb(h, s))
}

const { value: hue, listeners: hueListeners } = useRange(
  () => chosen.value.h,
  (h) => choose(h, chosen.value.s),
)
const { value: saturation, listeners: saturationListeners } = useRange(
  () => Math.round(chosen.value.s * 100),
  (percent) => choose(chosen.value.h, percent / 100),
)

// Without a reported color the sliders rest at a position that is not the strip's color.
const untouched = computed(
  () => !picked.value && hue.value === chosen.value.h && saturation.value === Math.round(chosen.value.s * 100),
)
const custom = computed(() =>
  props.rgb === null && untouched.value ? null : hsToRgb(hue.value ?? 0, (saturation.value ?? 0) / 100),
)

const isSelected = (rgb: Rgb) => props.rgb !== null && sameColor(props.rgb, rgb)
</script>

<style scoped>
.swatches {
  display: grid;
  gap: var(--led-space-3);
}

.grid {
  display: grid;
  /* Eight colors: two rows of four, so that none is left alone on a row. */
  grid-template-columns: repeat(4, minmax(0, 1fr));
  justify-items: center;
  gap: var(--led-space-2);
}

.swatch {
  width: var(--led-swatch-ring);
  height: var(--led-swatch-ring);
  padding: var(--led-stroke-strong);
  border: var(--led-stroke-strong) solid transparent;
  border-radius: var(--led-radius-round);
}

.swatch[aria-pressed='true'] {
  border-color: var(--led-fill);
}

.dot {
  box-sizing: border-box;
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  border: var(--led-stroke) solid var(--led-line);
  border-radius: var(--led-radius-round);
}

.check {
  display: grid;
  place-items: center;
  width: var(--led-icon);
  height: var(--led-icon);
  border-radius: var(--led-radius-round);
  background: var(--led-fill);
  color: var(--led-on-fill);
}
</style>
