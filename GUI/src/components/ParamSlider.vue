<template>
  <div class="led-field">
    <div class="led-field-head">
      <label :for="id">{{ spec.label }}</label>
      <output :for="id">{{ current }}</output>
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
import { useId, watch } from 'vue'
import { rangeFill, useRange } from '../lib/useRange'
import type { ParamSpec } from '../types'

const props = defineProps<{ spec: ParamSpec; value: number }>()
const emit = defineEmits<{ commit: [value: number]; preview: [value: number] }>()

const id = useId()
const { value: current, listeners } = useRange(
  () => props.value,
  (next) => emit('commit', next),
)
watch(current, (next) => next !== null && emit('preview', next))
</script>
