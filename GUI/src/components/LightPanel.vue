<template>
  <div ref="root" class="panel">
    <ModeSwitch :model-value="mode" @update:model-value="pick" />

    <template v-if="mode === 'color'">
      <Swatches
        :rgb="rgb"
        :disabled="disabled"
        :revision="revision"
        @pick="(next) => send('custom_color', colorParams('', next))"
      />
    </template>

    <template v-else>
      <InlineMessage v-if="failed" :text="strings.effectsFailed" retry @retry="load" />
      <p v-else-if="!effects" class="led-note">{{ strings.reading }}</p>
      <EffectList
        v-else
        :effects="effects"
        :selected="selected"
        :params="previewParams"
        :disabled="disabled"
        :hide-preview="hidePreview"
        @select="select"
      />

      <div v-if="spec" :key="spec.name" class="params">
        <div
          v-for="slot in colorSlots[spec.color]"
          :key="slot.prefix"
          class="led-field"
          role="group"
          :aria-label="slot.label"
        >
          <span aria-hidden="true">{{ slot.label }}</span>
          <Swatches
            :rgb="slotColor(values, slot.prefix)"
            :disabled="disabled"
            :revision="revision"
            @pick="(next) => change(colorParams(slot.prefix, next))"
          />
        </div>
        <ColorListInput
          v-if="spec.color === 'list'"
          :key="revision"
          :colors="values.colors as Rgb[]"
          @commit="(colors) => change({ colors })"
        />
        <ParamSlider
          v-for="param in spec.params"
          :key="`${param.name}-${revision}`"
          :spec="param"
          :value="values[param.name] as number"
          @commit="(value) => change({ [param.name]: value })"
        />
      </div>
    </template>

    <div class="messages"><slot /></div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { colorParams, colorSlots, defaultParams, slotColor, validParams } from '../lib/effectColors'
import { useRemount } from '../lib/useRemount'
import { useEffects } from '../state/effects'
import { strings } from '../strings'
import type { Rgb } from '../types'
import ColorListInput from './ColorListInput.vue'
import EffectList from './EffectList.vue'
import InlineMessage from './InlineMessage.vue'
import ModeSwitch from './ModeSwitch.vue'
import ParamSlider from './ParamSlider.vue'
import Swatches from './Swatches.vue'

const props = defineProps<{
  rgb: Rgb | null
  effect: string | null
  params: Record<string, unknown>
  disabled?: boolean
  /** For a screen that already shows the running effect. */
  hidePreview?: boolean
  /** Starts the effect. Resolves to false when nothing accepted it. */
  run: (effect: string, params: Record<string, unknown>) => Promise<boolean>
}>()

type Mode = 'color' | 'effects'
const mode = ref<Mode>('color')
// The panel opens on what the strip does, until the user chooses a side.
let chose = false
watch(
  () => props.effect,
  (effect) => {
    if (!chose) mode.value = effect ? 'effects' : 'color'
  },
  { immediate: true },
)
const pick = (next: Mode) => {
  chose = true
  mode.value = next
}
const { effects, failed, load } = useEffects()
const { revision, root, remount } = useRemount()
void load()

// The user's choice while the commands for it are on the way.
const chosen = ref<string | null>(null)
const draft = ref<Record<string, unknown>>({})
let inFlight = 0

const selected = computed(() => chosen.value ?? props.effect)
const spec = computed(() => effects.value?.find(({ name }) => name === selected.value))

const values = computed<Record<string, unknown>>(() => {
  if (!spec.value) return {}
  const base = spec.value.name === props.effect ? props.params : {}
  return { ...defaultParams(spec.value), ...validParams(spec.value, base), ...draft.value }
})

const previewParams = computed(() => ({ ...(props.rgb && colorParams('', props.rgb)), ...values.value }))

async function send(effect: string, params: Record<string, unknown>): Promise<void> {
  inFlight++
  const ok = await props.run(effect, params)
  inFlight--
  if (!ok || !inFlight) {
    chosen.value = null
    draft.value = {}
  }
  if (!ok) await remount()
}

function select(name: string): void {
  chosen.value = name
  draft.value = {}
  void send(name, {})
}

function change(patch: Record<string, unknown>): void {
  const { name } = spec.value!
  chosen.value = name
  draft.value = { ...draft.value, ...patch }
  void send(name, { ...draft.value })
}
</script>

<style scoped>
.panel,
.params {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-3);
}

.messages {
  position: sticky;
  bottom: var(--ion-safe-area-bottom, 0px);
  z-index: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-2);
  max-height: var(--led-messages-max);
  overflow-y: auto;
  padding: var(--led-space-2) 0;
  background: var(--led-bg);
}

/* Without this, the empty wrapper still takes a grid gap. */
.messages:empty {
  display: none;
}
</style>
