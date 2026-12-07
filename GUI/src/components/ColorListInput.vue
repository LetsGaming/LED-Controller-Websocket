<template>
  <div ref="root" class="color-list">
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
          @click="remove(index, $event)"
        >
          <ion-icon :icon="close" aria-hidden="true" />
        </button>
      </li>
    </ul>
    <button type="button" class="led-button" :disabled="list.length >= MAX_COLORS" @click="add($event)">
      {{ strings.addColor }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { IonIcon } from '@ionic/vue'
import { close } from 'ionicons/icons'
import { nextTick, ref, watch } from 'vue'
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
  () => JSON.stringify(props.colors),
  () => (list.value = [...props.colors]),
)

const root = ref<HTMLElement>()
// A button that is removed or disabled drops the keyboard focus.
const keepFocus = async (event: Event, index: number) => {
  const button = event.currentTarget as HTMLButtonElement
  await nextTick()
  if (button.isConnected && !button.disabled) return
  root.value?.querySelectorAll('input')[Math.min(index, list.value.length - 1)]?.focus()
}

const commit = (colors: Rgb[]) => {
  list.value = colors
  emit('commit', colors)
}
const change = (index: number, event: Event) => {
  const next = hexToRgb((event.target as HTMLInputElement).value)
  commit(list.value.map((color, i) => (i === index ? next : color)))
}
const remove = (index: number, event: Event) => {
  commit(list.value.filter((_, i) => i !== index))
  void keepFocus(event, index)
}
const add = (event: Event) => {
  commit([...list.value, [...WARM_WHITE]])
  void keepFocus(event, list.value.length - 1)
}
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
