<template>
  <ion-page>
    <ion-content>
      <div class="led-page">
        <h1 ref="heading" class="led-title" tabindex="-1">{{ strings.appTitle }}</h1>

        <p v-if="refused && !serverDown" class="led-note" role="status">{{ strings.refusedStrips(refused) }}</p>

        <InlineMessage v-if="serverDown" :text="`${strings.serverDown}. ${strings.checkServer}`" retry @retry="retryAll" />
        <p v-else-if="!loaded" class="led-note">{{ strings.reading }}</p>
        <div v-else-if="!strips.length">
          <p class="led-note">{{ strings.noStrips }}</p>
          <p class="led-note">{{ strings.connectStrip }}</p>
        </div>

        <template v-if="strips.length">
          <button type="button" class="led-button all" @click="router.push('/all')">
            <span>{{ strings.allStrips }}</span>
            <ion-icon :icon="chevronForward" aria-hidden="true" />
          </button>
          <ul class="strips">
            <li v-for="strip in strips" :key="strip.id">
              <StripTile
                :strip="strip"
                :freshness="freshness(strip.id)"
                :updated-at="updatedAt(strip.id)"
                @open="router.push(`/strip/${encodeURIComponent(strip.id)}`)"
                @power="(next) => power(strip.id, next)"
              />
              <InlineMessage
                v-if="message(strip.id)"
                :text="message(strip.id)!"
                :retry="!serverDown && freshness(strip.id) === 'failed'"
                @retry="retry(strip.id)"
              />
            </li>
          </ul>
        </template>
      </div>
    </ion-content>
  </ion-page>
</template>

<script setup lang="ts">
import { IonContent, IonIcon, IonPage, useIonRouter } from '@ionic/vue'
import { chevronForward } from 'ionicons/icons'
import { reactive, ref, watch } from 'vue'
import type { ApiError } from '../api/client'
import InlineMessage from '../components/InlineMessage.vue'
import StripTile from '../components/StripTile.vue'
import { keepFocus } from '../lib/keepFocus'
import { useLatest } from '../lib/useLatest'
import { usePageEntry } from '../lib/usePageEntry'
import { useViewPolling } from '../lib/useViewPolling'
import { useStrips } from '../state/strips'
import { messageFor, strings } from '../strings'

const heading = ref<HTMLElement | null>(null)
usePageEntry(strings.appTitle, () => heading.value?.focus())

const { strips, serverDown, refused, loaded, freshness, updatedAt, refresh, refreshOne, setPower } = useStrips()
const router = useIonRouter()
const errors = reactive(new Map<string, ApiError>())

useViewPolling(() => {
  errors.clear()
  void refresh()
})

const begin = useLatest()

async function power(id: string, on: boolean): Promise<void> {
  const { isLatest } = begin(id)
  errors.delete(id)
  const error = await setPower(id, on)
  // The failure of an older command says nothing about the state that a newer one set.
  if (error && isLatest()) errors.set(id, error)
}

const focusHeading = () => heading.value?.focus()

async function retryAll(): Promise<void> {
  await refresh()
  await keepFocus(focusHeading)
}

async function retry(id: string): Promise<void> {
  errors.delete(id)
  await refreshOne(id)
  if (freshness(id) === 'failed') await refresh()
  await keepFocus(focusHeading)
}

// An unreachable command is old news once the server state changes.
watch(serverDown, () => {
  for (const [id, error] of errors) if (error.kind === 'unreachable') errors.delete(id)
})

// The server-down message already covers an unreachable command and a tile that does not respond.
function message(id: string): string | null {
  const error = errors.get(id)
  if (error && !(serverDown.value && error.kind === 'unreachable')) return messageFor(error)
  return !serverDown.value && freshness(id) === 'failed' ? strings.checkStrip : null
}
</script>

<style scoped>
.all ion-icon {
  flex: none;
  font-size: var(--led-icon);
}

.all {
  justify-content: space-between;
  background: var(--led-surface);
}

.strips {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-items: start;
  gap: var(--led-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-2);
}

@media (min-width: 768px) {
  .strips {
    grid-template-columns: repeat(auto-fit, minmax(var(--led-tile-min), 1fr));
  }
}
</style>
