<template>
  <header class="head">
    <button type="button" class="led-button back" :aria-label="strings.back" @click="back">
      <ion-icon :icon="arrowBack" aria-hidden="true" />
    </button>
    <h1 ref="heading" class="led-title" tabindex="-1">{{ title }}</h1>
  </header>
</template>

<script setup lang="ts">
import { IonIcon, useIonRouter } from '@ionic/vue'
import { arrowBack } from 'ionicons/icons'
import { ref } from 'vue'
import { strings } from '../strings'

defineProps<{ title: string }>()

const heading = ref<HTMLElement | null>(null)
defineExpose({ focus: () => heading.value?.focus() })

const router = useIonRouter()
// A reload on this page leaves no history to go back to.
const back = () => (router.canGoBack() ? router.back() : router.navigate('/', 'back', 'replace'))
</script>

<style scoped>
.head {
  display: flex;
  align-items: center;
  gap: var(--led-space-2);
}

.back {
  flex: none;
  padding: 0;
  border: 0;
  font-size: var(--led-icon);
}
</style>
