<template>
  <section class="block" :aria-label="strings.schedule">
    <h2 class="led-heading">{{ strings.schedule }}</h2>
    <button type="button" class="led-button summary" :aria-expanded="open" :aria-controls="id" @click="open = !open">
      <span class="text">{{ scheduleSummary(schedule) }}</span>
      <ion-icon :icon="open ? chevronUp : chevronDown" aria-hidden="true" />
    </button>
    <!-- Above the settings, so that a failure stays in sight while they are open. -->
    <slot />
    <div :id="id">
      <ScheduleSettings
        v-if="open"
        :key="revision"
        :schedule="schedule"
        @change="(changes) => emit('change', changes)"
      />
    </div>
  </section>
</template>

<script setup lang="ts">
import { IonIcon } from '@ionic/vue'
import { chevronDown, chevronUp } from 'ionicons/icons'
import { ref, useId } from 'vue'
import { scheduleSummary } from '../lib/scheduleSummary'
import { strings } from '../strings'
import type { Schedule } from '../types'
import ScheduleSettings from './ScheduleSettings.vue'

// A new revision builds the settings again, to drop a value that the strip did not accept. The block stays open.
defineProps<{ schedule: Schedule; revision?: number }>()
const emit = defineEmits<{ change: [changes: Partial<Schedule>] }>()

const id = useId()
const open = ref(false)
</script>

<style scoped>
.block {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-2);
}

.summary {
  justify-content: space-between;
  gap: var(--led-space-3);
  text-align: start;
}

.summary ion-icon {
  flex: none;
  font-size: var(--led-icon);
}
</style>
