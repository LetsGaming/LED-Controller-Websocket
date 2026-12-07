<template>
  <div class="color-list">
    <ul>
      <li v-for="(color, index) in list" :key="index">
        <input
          type="color"
          class="led-color-input"
          :aria-label="strings.colorNumber(index + 1)"
          :value="rgbToHex(color)"
          @change="change(index, $event)"
        />
        <button
          type="button"
          class="led-button"
          :aria-label="strings.removeColor(index + 1)"
          :disabled="list.length <= MIN_COLORS"
          @click="remove(index)"
        >
          <ion-icon :icon="close" aria-hidden="true" />
        </button>
      </li>
    </ul>
    <button type="button" class="led-button" :disabled="list.length >= MAX_COLORS" @click="add">
      {{ strings.addColor }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { IonIcon } from '@ionic/vue'
import { close } from 'ionicons/icons'
import { ref, watch } from 'vue'
import { hexToRgb, rgbToHex } from '../lib/color'
import { WARM_WHITE } from '../lib/palette'
import { strings } from '../strings'
import type { Rgb } from '../types'

const MIN_COLORS = 2
const MAX_COLORS = 8

const props = defineProps<{ colors: Rgb[] }>()
const emit = defineEmits<{ commit: [colors: Rgb[]] }>()

// A local copy, so a second edit before the strip answers builds on the first.
const list = ref<Rgb[]>([...props.colors])
watch(
  () => props.colors,
  (colors) => (list.value = [...colors]),
)

const commit = (colors: Rgb[]) => {
  list.value = colors
  emit('commit', colors)
}
const change = (index: number, event: Event) => {
  const next = hexToRgb((event.target as HTMLInputElement).value)
  commit(list.value.map((color, i) => (i === index ? next : color)))
}
const remove = (index: number) => commit(list.value.filter((_, i) => i !== index))
const add = () => commit([...list.value, [...WARM_WHITE]])
</script>

<style scoped>
.color-list {
  display: grid;
  gap: var(--led-space-3);
}

ul {
  display: flex;
  flex-wrap: wrap;
  gap: var(--led-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: flex;
  gap: var(--led-space-1);
}

.led-color-input {
  box-sizing: border-box;
  width: var(--led-target);
  height: var(--led-target);
  padding: var(--led-space-1);
  border: var(--led-stroke) solid var(--led-line);
  border-radius: var(--led-radius-control);
  background: transparent;
  cursor: pointer;
}
</style>
