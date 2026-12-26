<template>
  <ion-page>
    <ion-content>
      <div ref="root" class="led-page">
        <div>
          <PageHeader ref="header" :title="name" />
          <p class="led-note state">
            <span v-for="line in lines" :key="line">{{ line }}</span>
          </p>
          <span class="led-visually-hidden" role="status">{{ announcement }}</span>
        </div>

        <InlineMessage v-if="serverDown" :text="`${strings.serverDown}. ${strings.checkServer}`" retry @retry="retry" />
        <InlineMessage
          v-else-if="status === 'failed'"
          :text="strip ? strings.checkStrip : strings.stripNotConnected"
          retry
          @retry="retry"
        />

        <div v-if="strip || status !== 'failed'" class="led-columns">
          <div class="led-column">
            <div class="preview" :class="{ muted: status === 'stale' || status === 'failed' }">
              <EffectPreview v-if="state?.on && state.effect" :effect="state.effect" :params="state.params" />
              <ColorBar
                v-else
                :rgb="state?.rgb_color ?? null"
                :off="state?.on === false"
                :label="state?.on && state.rgb_color ? colorName(state.rgb_color) : undefined"
              />
              <PowerButton :on="state?.on ?? null" :strip-name="name" @toggle="power" />
            </div>
            <InlineMessage v-if="error?.area === 'power'" :text="error.text" />
            <BrightnessSlider
              :key="revision"
              :value="state?.brightness ?? null"
              :disabled="!state"
              @commit="brightness"
            />
            <InlineMessage v-if="error?.area === 'brightness'" :text="error.text" />
            <template v-if="state?.schedule">
              <ScheduleBlock :revision="scheduleRevision" :schedule="state.schedule" @change="schedule">
                <InlineMessage v-if="error?.area === 'schedule'" :text="error.text" />
              </ScheduleBlock>
            </template>
          </div>

          <fieldset class="led-column led-fieldset" :disabled="!state">
            <LightPanel
              :rgb="state?.rgb_color ?? null"
              :effect="state?.effect ?? null"
              :params="state?.params ?? {}"
              :disabled="!state"
              :run="light"
              hide-preview
            >
              <InlineMessage v-if="error?.area === 'light'" :text="error.text" />
            </LightPanel>
          </fieldset>

        </div>
      </div>
    </ion-content>
  </ion-page>
</template>

<script setup lang="ts">
import { IonContent, IonPage } from '@ionic/vue'
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import type { ApiError } from '../api/client'
import BrightnessSlider from '../components/BrightnessSlider.vue'
import ColorBar from '../components/ColorBar.vue'
import EffectPreview from '../components/EffectPreview.vue'
import InlineMessage from '../components/InlineMessage.vue'
import LightPanel from '../components/LightPanel.vue'
import PageHeader from '../components/PageHeader.vue'
import PowerButton from '../components/PowerButton.vue'
import ScheduleBlock from '../components/ScheduleBlock.vue'
import { keepFocus } from '../lib/keepFocus'
import { colorName } from '../lib/palette'
import { useLatest } from '../lib/useLatest'
import { usePageEntry } from '../lib/usePageEntry'
import { useRemount } from '../lib/useRemount'
import { useStateLines } from '../lib/useStateLines'
import { useViewPolling } from '../lib/useViewPolling'
import { useStrips } from '../state/strips'
import { messageFor, strings } from '../strings'
import type { Schedule, Strip } from '../types'

type Area = 'power' | 'brightness' | 'light' | 'schedule'

const store = useStrips()
const { serverDown } = store
// Read once: the route changes while Ionic still holds this page.
const id = String(useRoute().params.id)

// The list drops a strip that disconnects; this screen keeps what it last showed.
const strip = computed<Strip | undefined>((last) => store.strips.value.find((item) => item.id === id) ?? last)
const name = computed(() => strip.value?.name ?? strings.unknownStrip)
const header = ref<InstanceType<typeof PageHeader> | null>(null)
usePageEntry(name, () => header.value?.focus())
const status = computed(() => store.freshness(id))
const { hasValue, lines, announcement } = useStateLines(() => ({
  freshness: status.value,
  updatedAt: store.updatedAt(id),
  on: strip.value?.state.on,
  effect: strip.value?.state.effect,
}))
const state = computed(() => (hasValue.value ? strip.value!.state : null))

const error = ref<{ area: Area; text: string } | null>(null)
const { revision, root, remount } = useRemount()
const scheduleRevision = ref(0)

async function read(): Promise<void> {
  await store.refreshOne(id)
  // A single read cannot tell a missing strip from a missing server; the list can.
  if (serverDown.value || store.freshness(id) === 'failed') await store.refresh()
}

async function retry(): Promise<void> {
  await read()
  await keepFocus(() => header.value?.focus())
}

useViewPolling(() => {
  error.value = null
  void read()
})

const begin = useLatest<Area>()

// A failure counts as success when a newer command of the same area exists, so it changes nothing.
async function command(
  area: Area,
  send: () => Promise<ApiError | null>,
  describe: (failure: ApiError) => string = messageFor,
): Promise<boolean> {
  const { isLatest } = begin(area)
  error.value = null
  const failure = await send()
  if (!isLatest()) return true
  if (failure) error.value = { area, text: describe(failure) }
  return !failure
}

const power = (on: boolean) => command('power', () => store.setPower(id, on))
const brightness = async (value: number) => {
  if (!(await command('brightness', () => store.setBrightness(id, value)))) await remount()
}
const schedule = async (changes: Partial<Schedule>) => {
  // The strip refuses sunset when it has no location and may not look one up. The server passes a refusal
  // of a strip on as strip_error.
  const describe = (failure: ApiError) =>
    changes.on_at_sunset && failure.code === 'strip_error' ? strings.sunsetUnavailable : messageFor(failure)
  if (!(await command('schedule', () => store.setSchedule(id, changes), describe))) await remount(scheduleRevision)
}
const light = (effect: string, params: Record<string, unknown>) =>
  command('light', () => store.startEffect(id, effect, params))
</script>

<style scoped>
.state {
  /* Starts where the title does, beside the back button. */
  padding-inline-start: calc(var(--led-target) + var(--led-space-2));
  display: flex;
  flex-wrap: wrap;
  column-gap: var(--led-space-3);
  overflow-wrap: anywhere;
}

.preview {
  display: flex;
  align-items: center;
  gap: var(--led-space-3);
}

.preview :deep(.color-bar) {
  flex: 1;
  height: var(--led-power);
  border-radius: var(--led-radius-tile);
}

.preview :deep(.effect-preview) {
  flex: 1;
  min-width: 0;
  height: var(--led-power);
  border-radius: var(--led-radius-tile);
}

.muted :deep(.effect-preview),
.muted :deep(.fill) {
  opacity: var(--led-disabled-opacity);
}
</style>
