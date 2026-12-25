<template>
  <div class="led-field">
    <div class="led-field-head">
      <label :for="id">{{ spec.label }}</label>
      <output :for="id">{{ format && current !== null ? format(current) : current }}</output>
    </div>
    <input
      :id="id"
      type="range"
      class="led-range"
      :min="spec.min"
      :max="spec.max"
      :value="current"
      :style="rangeFill(current, spec.min, spec.max)"
      v-on="listeners"
    />
  </div>
</template>

<script setup lang="ts">
import { useId } from 'vue'
import { rangeFill, useRange } from '../lib/useRange'
import type { ParamSpec } from '../types'

// `format` words the value, for a number that means little by itself.
const props = defineProps<{ spec: ParamSpec; value: number; format?: (value: number) => string }>()
const emit = defineEmits<{ commit: [value: number] }>()

const id = useId()
const { value: current, listeners } = useRange(
  () => props.value,
  (next) => emit('commit', next),
)
</script>
