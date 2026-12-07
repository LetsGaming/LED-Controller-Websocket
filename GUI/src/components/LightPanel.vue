<template>
  <div ref="root" class="panel">
    <ModeSwitch v-model="mode" />

    <template v-if="mode === 'color'">
      <Swatches
        :rgb="rgb"
        :disabled="disabled"
        :revision="revision"
        @pick="(next) => send('custom_color', colorParams('', next))"
      />
      <slot />
    </template>

    <template v-else>
      <InlineMessage v-if="failed" :text="strings.effectsFailed" retry @retry="load" />
      <p v-else-if="!effects" class="led-note">{{ strings.reading }}</p>
      <EffectList v-else :effects="effects" :selected="selected" :disabled="disabled" @select="select" />
      <slot />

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
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { colorParams, colorSlots, defaultParams, slotColor, validParams } from '../lib/effectColors'
import { loadParams, saveParams } from '../lib/effectMemory'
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
  memoryId: string
  rgb: Rgb | null
  effect: string | null
  params: Record<string, unknown>
  disabled?: boolean
  /** Starts the effect. Resolves to false when nothing accepted it. */
  run: (effect: string, params: Record<string, unknown>) => Promise<boolean>
}>()

const mode = ref<'color' | 'effects'>('color')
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
  const { name } = spec.value
  const base = name === props.effect ? props.params : loadParams(props.memoryId, name)
  return { ...defaultParams(spec.value), ...validParams(spec.value, base), ...draft.value }
})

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
  const effect = effects.value!.find((item) => item.name === name)!
  void send(name, validParams(effect, loadParams(props.memoryId, name)))
}

function change(patch: Record<string, unknown>): void {
  const { name } = spec.value!
  chosen.value = name
  draft.value = { ...draft.value, ...patch }
  const params = { ...values.value }
  saveParams(props.memoryId, name, params)
  void send(name, params)
}
</script>

<style scoped>
.panel,
.params {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-3);
}
</style>
