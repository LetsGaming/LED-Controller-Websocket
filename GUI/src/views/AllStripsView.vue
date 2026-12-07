<template>
  <ion-page>
    <ion-content>
      <div ref="root" class="led-page">
        <PageHeader :title="strings.allStrips" />

        <div class="led-columns">
          <div class="led-column">
            <div class="power">
              <button type="button" class="led-button" @click="power(true)">{{ strings.allOn }}</button>
              <button type="button" class="led-button" @click="power(false)">{{ strings.allOff }}</button>
            </div>
            <template v-if="error?.area === 'power'">
              <InlineMessage v-for="(text, index) in error.texts" :key="index" :text="text" />
            </template>
            <BrightnessSlider :key="revision" :value="sentBrightness" @commit="brightness" />
            <template v-if="error?.area === 'brightness'">
              <InlineMessage v-for="(text, index) in error.texts" :key="index" :text="text" />
            </template>
          </div>

          <div class="led-column">
            <LightPanel memory-id="all" :rgb="sent.rgb" :effect="sent.effect" :params="sent.params" :run="light">
              <template v-if="error?.area === 'light'">
                <InlineMessage v-for="(text, index) in error.texts" :key="index" :text="text" />
              </template>
            </LightPanel>
          </div>
        </div>
      </div>
    </ion-content>
  </ion-page>
</template>

<script setup lang="ts">
import { IonContent, IonPage } from '@ionic/vue'
import { ref } from 'vue'
import { ApiError } from '../api/client'
import * as api from '../api/strips'
import BrightnessSlider from '../components/BrightnessSlider.vue'
import InlineMessage from '../components/InlineMessage.vue'
import LightPanel from '../components/LightPanel.vue'
import PageHeader from '../components/PageHeader.vue'
import { slotColor } from '../lib/effectColors'
import { useRemount } from '../lib/useRemount'
import { messageFor, strings } from '../strings'
import type { Rgb, StripResult } from '../types'

type Area = 'power' | 'brightness' | 'light'

const error = ref<{ area: Area; texts: string[] } | null>(null)
const { revision, root, remount } = useRemount()
// No state is read for all strips: these hold what was last sent.
const sentBrightness = ref<number | null>(null)
const sent = ref<{ rgb: Rgb | null; effect: string | null; params: Record<string, unknown> }>({
  rgb: null,
  effect: null,
  params: {},
})
let latest = 0

// Resolves to true when at least one strip accepted the command.
async function command(area: Area, send: () => Promise<StripResult[]>): Promise<boolean> {
  const current = ++latest
  error.value = null
  let texts: string[]
  let accepted = false
  try {
    const results = await send()
    accepted = results.some(({ ok }) => ok)
    texts = results.length
      ? results
          .filter(({ ok }) => !ok)
          .map((result) => strings.stripFailed(result.name, messageFor(new ApiError('http', result.error?.code))))
      : [strings.noStrips]
  } catch (failure) {
    if (!(failure instanceof ApiError)) throw failure
    texts = [messageFor(failure)]
  }
  if (current === latest && texts.length) error.value = { area, texts }
  return accepted
}

const power = (on: boolean) => command('power', () => api.allPower(on))

async function brightness(value: number): Promise<void> {
  if (await command('brightness', () => api.allBrightness(value))) sentBrightness.value = value
  else await remount()
}

async function light(effect: string, params: Record<string, unknown>): Promise<boolean> {
  const accepted = await command('light', () => api.allEffect(effect, params))
  if (accepted) {
    sent.value =
      effect === 'custom_color'
        ? { rgb: slotColor(params, ''), effect: null, params: {} }
        : { rgb: null, effect, params }
  }
  return accepted
}
</script>

<style scoped>
.power {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--led-space-2);
}
</style>
