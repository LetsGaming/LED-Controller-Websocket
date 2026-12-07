<template>
  <div class="tile" :class="{ muted: freshness === 'stale' || freshness === 'failed' }">
    <button type="button" class="led-button body" @click="emit('open')">
      <span class="led-visually-hidden">{{ strings.openStrip }}</span>
      <span class="name">{{ strip.name }}</span>
      <span class="state">
        <span v-for="line in lines" :key="line">{{ line }}</span>
      </span>
      <ColorBar :rgb="hasValue ? strip.state.rgb_color : null" />
    </button>
    <PowerButton
      :on="hasValue ? strip.state.on : null"
      :strip-name="strip.name"
      @toggle="(next) => emit('power', next)"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import type { Freshness } from '../state/strips'
import { strings } from '../strings'
import type { Strip } from '../types'
import ColorBar from './ColorBar.vue'
import PowerButton from './PowerButton.vue'

const MINUTE_MS = 60_000

const props = defineProps<{ strip: Strip; freshness: Freshness; updatedAt: number | null }>()
const emit = defineEmits<{ open: []; power: [next: boolean] }>()

const now = ref(Date.now())
const timer = setInterval(() => (now.value = Date.now()), MINUTE_MS / 2)
onUnmounted(() => clearInterval(timer))

const hasValue = computed(() => props.freshness !== 'never' && props.updatedAt !== null)

const lines = computed(() => {
  const power = hasValue.value ? [props.strip.state.on ? strings.on : strings.off] : []
  if (props.freshness === 'never') return [strings.reading]
  if (props.freshness === 'failed') return [...power, strings.notResponding]
  if (props.freshness === 'stale' && props.updatedAt !== null) {
    // `now` can be older than the last read.
    const age = Math.max(now.value, props.updatedAt) - props.updatedAt
    return [...power, strings.updatedAgo(Math.floor(age / MINUTE_MS))]
  }
  return power
})
</script>

<style scoped>
.tile {
  display: flex;
  align-items: center;
  gap: var(--led-space-3);
  padding: var(--led-space-3);
  border-radius: var(--led-radius-tile);
  background: var(--led-surface);
}

.body {
  position: relative;
  flex: 1;
  flex-direction: column;
  align-items: stretch;
  min-width: 0;
  padding: var(--led-space-1);
  border: 0;
  text-align: start;
}

.name {
  overflow-wrap: anywhere;
  font-size: var(--led-font-name);
  font-weight: var(--led-weight-strong);
}

.state {
  display: flex;
  flex-wrap: wrap;
  column-gap: var(--led-space-3);
  color: var(--led-muted);
  font-size: var(--led-font-meta);
}

.muted :deep(.fill) {
  opacity: var(--led-disabled-opacity);
}
</style>
