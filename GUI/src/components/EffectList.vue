<template>
  <ul class="effects">
    <li v-for="effect in effects" :key="effect.name">
      <button
        type="button"
        class="led-button effect"
        :aria-pressed="selected === effect.name"
        :disabled="disabled"
        @click="emit('select', effect.name)"
      >
        <span>{{ effect.label }}</span>
        <span v-if="selected === effect.name" class="check">
          <ion-icon :icon="checkmark" aria-hidden="true" />
        </span>
      </button>
    </li>
  </ul>
</template>

<script setup lang="ts">
import { IonIcon } from '@ionic/vue'
import { checkmark } from 'ionicons/icons'
import type { EffectSpec } from '../types'

defineProps<{ effects: EffectSpec[]; selected: string | null; disabled?: boolean }>()
const emit = defineEmits<{ select: [name: string] }>()
</script>

<style scoped>
.effects {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(calc(var(--led-target) * 3), 1fr));
  gap: var(--led-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.effect {
  justify-content: space-between;
  width: 100%;
  height: 100%;
  background: var(--led-surface);
  text-align: start;
}

.effect[aria-pressed='true'] {
  border-color: var(--led-fill);
  border-width: var(--led-stroke-strong);
  font-weight: var(--led-weight-strong);
}

.check {
  display: inline-flex;
  flex: none;
  font-size: var(--led-icon);
}
</style>
