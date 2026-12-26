<template>
  <div class="schedule">
    <div class="use">
      <span :id="id">{{ strings.useSchedule }}</span>
      <button
        type="button"
        class="led-switch"
        role="switch"
        :aria-labelledby="id"
        :aria-checked="schedule.enabled"
        :disabled="disabled"
        @click="emit('change', { enabled: !schedule.enabled })"
      >
        <span class="led-switch-track"><span class="led-switch-thumb" /></span>
      </button>
    </div>

    <p v-if="!schedule.enabled" class="led-note">{{ strings.scheduleUnused }}</p>

    <div v-for="row in rows" :key="row.label" class="led-field">
      <span aria-hidden="true">{{ row.label }}</span>
      <div class="choices" role="group" :aria-label="row.label">
        <button
          v-for="choice in row.choices"
          :key="choice.label"
          type="button"
          class="led-button choice"
          :aria-pressed="choice.active"
          :disabled="disabled"
          @click="choice.active || emit('change', choice.changes)"
        >
          {{ choice.label }}
        </button>
      </div>
      <TimeField
        v-if="row.time"
        :label="row.time.label"
        :value="row.time.value"
        :disabled="disabled"
        @commit="(value) => emit('change', { [row.time!.key]: value })"
      />
      <ParamSlider
        v-if="row.offset"
        :spec="offsetSpec"
        :value="schedule.sunset_offset"
        :format="offsetText"
        @commit="(value) => emit('change', { sunset_offset: value })"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, useId } from 'vue'
import { strings } from '../strings'
import type { Schedule } from '../types'
import ParamSlider from './ParamSlider.vue'
import TimeField from './TimeField.vue'

type TimeKey = 'on_time' | 'off_time'

const DEFAULT_ON = '18:00'
const DEFAULT_OFF = '00:00'
const offsetSpec = { name: 'sunset_offset', min: -120, max: 120, default: 0, label: strings.sunsetOffset }

const props = defineProps<{ schedule: Schedule; disabled?: boolean }>()
const emit = defineEmits<{ change: [changes: Partial<Schedule>] }>()

const rows = computed(() => {
  const { on_at_sunset: sunset, on_time: onTime, off_time: offTime } = props.schedule
  const timeField = (key: TimeKey, label: string, value: string) => ({ key, label, value })
  return [
    {
      label: strings.turnOn,
      choices: [
        { label: strings.never, active: !sunset && !onTime, changes: { on_at_sunset: false, on_time: '' } },
        {
          label: strings.atTime,
          active: !sunset && !!onTime,
          changes: { on_at_sunset: false, on_time: onTime || DEFAULT_ON },
        },
        { label: strings.atSunset, active: sunset, changes: { on_at_sunset: true } },
      ],
      time: !sunset && onTime ? timeField('on_time', strings.turnOnTime, onTime) : null,
      offset: sunset,
    },
    {
      label: strings.turnOff,
      choices: [
        { label: strings.never, active: !offTime, changes: { off_time: '' } },
        { label: strings.atTime, active: !!offTime, changes: { off_time: offTime || DEFAULT_OFF } },
      ],
      time: offTime ? timeField('off_time', strings.turnOffTime, offTime) : null,
      offset: false,
    },
  ]
})

const id = useId()

function offsetText(minutes: number): string {
  if (!minutes) return strings.exactlySunset
  return minutes < 0 ? strings.beforeSunset(-minutes) : strings.afterSunset(minutes)
}
</script>

<style scoped>
.schedule {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-3);
}

.use {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--led-space-3);
  min-height: var(--led-target);
}

.schedule .led-field {
  gap: var(--led-space-2);
}

.choice[aria-pressed='true'] {
  border-color: var(--led-fill);
  background: var(--led-fill);
  color: var(--led-on-fill);
  font-weight: var(--led-weight-strong);
}

.choices {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  gap: var(--led-space-1);
}
</style>
