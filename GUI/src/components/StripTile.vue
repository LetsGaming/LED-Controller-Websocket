<template>
  <div class="tile" :class="{ muted: freshness === 'stale' || freshness === 'failed' }">
    <button type="button" class="led-button body" @click="emit('open')">
      <span class="led-visually-hidden">{{ strings.openStrip }}</span>
      <span class="name">{{ strip.name }}</span>
      <span class="state">
        <span v-for="line in lines" :key="line">{{ line }}</span>
      </span>
      <EffectPreview v-if="running" :effect="running" :params="strip.state.params" />
      <ColorBar v-else :rgb="color" :off="off" :label="color && !off ? colorName(color) : undefined" />
    </button>
    <span class="led-visually-hidden" role="status">{{ spoken }}</span>
    <PowerButton
      :on="hasValue ? strip.state.on : null"
      :strip-name="strip.name"
      @toggle="(next) => emit('power', next)"
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { colorName } from '../lib/palette'
import { useStateLines } from '../lib/useStateLines'
import type { Freshness } from '../state/strips'
import { strings } from '../strings'
import type { Strip } from '../types'
import ColorBar from './ColorBar.vue'
import EffectPreview from './EffectPreview.vue'
import PowerButton from './PowerButton.vue'

const props = defineProps<{ strip: Strip; freshness: Freshness; updatedAt: number | null }>()
const emit = defineEmits<{ open: []; power: [next: boolean] }>()

const { hasValue, lines, announcement } = useStateLines(() => ({
  freshness: props.freshness,
  updatedAt: props.updatedAt,
  on: props.strip.state.on,
  effect: props.strip.state.effect,
}))
const color = computed(() => (hasValue.value ? props.strip.state.rgb_color : null))
const off = computed(() => hasValue.value && !props.strip.state.on)
const running = computed(() => (hasValue.value && props.strip.state.on ? props.strip.state.effect : null))
const spoken = computed(() => announcement.value && strings.stripFailed(props.strip.name, announcement.value))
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
  overflow-wrap: anywhere;
  color: var(--led-muted);
  font-size: var(--led-font-meta);
}

.body :deep(.effect-preview) {
  height: var(--led-color-bar);
  border-radius: var(--led-radius-round);
}

.muted :deep(.effect-preview),
.muted :deep(.fill) {
  opacity: var(--led-disabled-opacity);
}
</style>
