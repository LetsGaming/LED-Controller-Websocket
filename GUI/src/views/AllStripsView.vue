<template>
  <ion-page>
    <ion-content>
      <div ref="root" class="led-page">
        <PageHeader ref="header" :title="strings.allStrips" />

        <div class="led-columns">
          <div class="led-column">
            <div>
              <div class="power">
                <button type="button" class="led-button" @click="power(true)">{{ strings.allOn }}</button>
                <button type="button" class="led-button" @click="power(false)">{{ strings.allOff }}</button>
              </div>
              <p class="led-note sent" role="status">{{ confirmation }}</p>
            </div>
            <template v-if="errors.power">
              <InlineMessage v-for="(text, index) in errors.power" :key="index" :text="text" />
            </template>
            <BrightnessSlider :key="revision" :value="sentBrightness" @commit="brightness" />
            <template v-if="errors.brightness">
              <InlineMessage v-for="(text, index) in errors.brightness" :key="index" :text="text" />
            </template>
          </div>

          <div class="led-column">
            <LightPanel :rgb="sent.rgb" :effect="sent.effect" :params="sent.params" :run="light">
              <template v-if="errors.light">
                <InlineMessage v-for="(text, index) in errors.light" :key="index" :text="text" />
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
import { reactive, ref } from 'vue'
import { ApiError } from '../api/client'
import * as api from '../api/strips'
import BrightnessSlider from '../components/BrightnessSlider.vue'
import InlineMessage from '../components/InlineMessage.vue'
import LightPanel from '../components/LightPanel.vue'
import PageHeader from '../components/PageHeader.vue'
import { slotColor } from '../lib/effectColors'
import { useLatest } from '../lib/useLatest'
import { usePageEntry } from '../lib/usePageEntry'
import { useRemount } from '../lib/useRemount'
import { messageFor, strings } from '../strings'
import type { Rgb, StripResult } from '../types'

type Area = 'power' | 'brightness' | 'light'

const header = ref<InstanceType<typeof PageHeader> | null>(null)
usePageEntry(strings.allStrips, () => header.value?.focus())
const errors = reactive<Partial<Record<Area, string[]>>>({})
const { revision, root, remount } = useRemount()
// No state is read for all strips: these hold what was last sent.
const sentBrightness = ref<number | null>(null)
const sent = ref<{ rgb: Rgb | null; effect: string | null; params: Record<string, unknown> }>({
  rgb: null,
  effect: null,
  params: {},
})
const begin = useLatest<Area>()
const shown: Record<Area, number> = { power: 0, brightness: 0, light: 0 }

// `superseded` says that a newer command of the same area exists, so a failure of this one changes nothing.
// `accepted` is false for a command that is older than the one on screen.
async function command(area: Area, send: () => Promise<StripResult[]>) {
  const { seq, isLatest } = begin(area)
  delete errors[area]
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
  const superseded = !isLatest()
  if (!superseded && texts.length) errors[area] = texts
  // The strips run an accepted command also when a newer one fails later.
  accepted &&= seq > shown[area]
  if (accepted) shown[area] = seq
  return { accepted, superseded }
}

// All on and All off change nothing on this screen, so it says that they arrived.
const confirmation = ref('')

async function power(on: boolean): Promise<void> {
  confirmation.value = ''
  let count = 0
  const { superseded } = await command('power', async () => {
    const results = await api.allPower(on)
    count = results.length
    return results
  })
  if (!superseded && !errors.power && count) confirmation.value = strings.sentTo(count)
}

async function brightness(value: number): Promise<void> {
  const { accepted, superseded } = await command('brightness', () => api.allBrightness(value))
  if (accepted) sentBrightness.value = value
  // Not while a newer command waits: the slider shows the value of that one.
  else if (!superseded) await remount()
}

async function light(effect: string, params: Record<string, unknown>): Promise<boolean> {
  const { accepted, superseded } = await command('light', () => api.allEffect(effect, params))
  if (accepted) {
    if (effect === 'custom_color') {
      const rgb = slotColor(params, '')
      sent.value = { rgb: 'red' in params ? rgb : null, effect: null, params: {} }
    } else {
      const kept = effect === sent.value.effect ? sent.value.params : {}
      sent.value = { rgb: null, effect, params: { ...kept, ...params } }
    }
  }
  return accepted || superseded
}
</script>

<style scoped>
.power {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--led-space-2);
}
</style>
