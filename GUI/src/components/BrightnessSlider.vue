<template>
  <div class="led-field">
    <div class="led-field-head">
      <label :for="id">{{ strings.brightness }}</label>
      <output v-if="percent !== null" class="figure" :for="id">{{ percent }}%</output>
    </div>
    <input
      :id="id"
      type="range"
      class="led-range"
      min="0"
      max="100"
      :value="percent ?? UNSET_POSITION"
      :aria-valuetext="percent === null ? strings.notSet : `${percent}%`"
      :style="rangeFill(percent, 0, 100)"
      :disabled="disabled"
      v-on="listeners"
    />
  </div>
</template>

<script setup lang="ts">
import { useId } from 'vue'
import { brightnessToPercent, percentToBrightness } from '../lib/color'
import { rangeFill, useRange } from '../lib/useRange'
import { strings } from '../strings'

// Without a value the thumb must not look like 0%.
const UNSET_POSITION = 50

const props = defineProps<{ value: number | null; disabled?: boolean }>()
const emit = defineEmits<{ commit: [value: number] }>()

const id = useId()
const { value: percent, listeners } = useRange(
  () => (props.value === null ? null : brightnessToPercent(props.value)),
  (next) => emit('commit', percentToBrightness(next)),
)
</script>

<style scoped>
.figure {
  font-size: var(--led-font-figure);
  font-weight: var(--led-weight-strong);
  font-variant-numeric: tabular-nums;
}
</style>
