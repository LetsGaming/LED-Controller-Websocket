<template>
  <button
    type="button"
    class="led-button power"
    :aria-label="strings.power(stripName)"
    :aria-pressed="on === null ? undefined : on"
    :disabled="disabled || on === null"
    @click="emit('toggle', !on)"
  >
    <ion-icon :icon="power" aria-hidden="true" />
  </button>
</template>

<script setup lang="ts">
import { IonIcon } from '@ionic/vue'
import { power } from 'ionicons/icons'
import { strings } from '../strings'

defineProps<{ on: boolean | null; stripName: string; disabled?: boolean }>()
const emit = defineEmits<{ toggle: [next: boolean] }>()
</script>

<style scoped>
.power {
  flex: none;
  width: var(--led-power);
  height: var(--led-power);
  padding: 0;
  border-width: var(--led-stroke-strong);
  border-radius: var(--led-radius-round);
  font-size: var(--led-icon);
}

.power[aria-pressed='true'] {
  border-color: var(--led-fill);
  background: var(--led-fill);
  color: var(--led-on-fill);
}
</style>
