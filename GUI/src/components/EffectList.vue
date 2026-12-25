<template>
  <div class="effects">
    <div class="top">
      <div v-if="current" class="hero">
        <EffectPreview v-if="!hidePreview" class="large" :effect="current.name" :params="params" />
        <span class="selected">{{ strings.selectedEffect(current.groupName, current.title) }}</span>
        <span v-if="current.description" class="led-note">{{ current.description }}</span>
      </div>
      <div class="filter" role="group" :aria-label="strings.filter">
        <button
          v-for="option in filters"
          :key="option.label"
          type="button"
          class="led-button chip"
          :aria-pressed="filter === option.value"
          :disabled="disabled"
          @click="filter = option.value"
        >
          {{ option.label }}
        </button>
      </div>
    </div>

    <section v-for="section in shown" :key="section.group" :aria-label="strings.effectGroups[section.group]">
      <h2 v-if="!filter" class="led-heading heading">{{ strings.effectGroups[section.group] }}</h2>
      <ul class="tiles">
        <li v-for="item in section.items" :key="item.name">
          <button
            type="button"
            class="led-button effect"
            :aria-pressed="selected === item.name"
            :disabled="disabled"
            @click="emit('select', item.name)"
          >
            <EffectPreview :effect="item.name" :params="selected === item.name ? params : color" />
            <span class="name">
              <span>{{ item.title }}</span>
              <span v-if="selected === item.name" class="check">
                <ion-icon :icon="checkmark" aria-hidden="true" />
              </span>
            </span>
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup lang="ts">
import { IonIcon } from '@ionic/vue'
import { checkmark } from 'ionicons/icons'
import { computed, ref } from 'vue'
import { effectInfo, GROUPS, type Group } from '../lib/effectPreview'
import { strings } from '../strings'
import type { EffectSpec } from '../types'
import EffectPreview from './EffectPreview.vue'

const props = defineProps<{
  effects: EffectSpec[]
  selected: string | null
  /** The values of the selected effect. Its colour also shows on the other tiles. */
  params: Record<string, unknown>
  disabled?: boolean
  hidePreview?: boolean
}>()
const emit = defineEmits<{ select: [name: string] }>()

const filter = ref<Group | null>(null)

const items = computed(() =>
  props.effects
    .map((effect) => {
      const { group, groupName, name: title, description } = effectInfo(effect)
      return { name: effect.name, group, groupName, title, description }
    })
    .sort((a, b) => a.title.localeCompare(b.title)),
)
const current = computed(() => items.value.find(({ name }) => name === props.selected))
const sections = computed(() =>
  GROUPS.map((group) => ({ group, items: items.value.filter((item) => item.group === group) })).filter(
    (section) => section.items.length,
  ),
)
const shown = computed(() => sections.value.filter(({ group }) => !filter.value || group === filter.value))
const filters = computed(() => [
  { value: null, label: strings.allEffects },
  ...sections.value.map(({ group }) => ({ value: group, label: strings.effectGroups[group] })),
])

const color = computed(() => {
  const { red, green, blue } = props.params
  return { red, green, blue }
})
</script>

<style scoped>
.effects {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-3);
}

.top {
  position: sticky;
  top: var(--ion-safe-area-top, 0px);
  z-index: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-2);
  padding: var(--led-space-2) 0;
  background: var(--led-bg);
}

@media (max-height: 600px) {
  .top {
    position: static;
  }

  .effects .effect {
    scroll-margin-top: 0;
  }
}

.hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--led-space-1);
}

.large {
  height: var(--led-target);
}

.filter {
  display: flex;
  flex-wrap: wrap;
  gap: var(--led-space-2);
}

.chip {
  border: 0;
  border-radius: var(--led-radius-round);
  background: var(--led-sunk);
}

.chip[aria-pressed='true'] {
  background: var(--led-fill);
  color: var(--led-on-fill);
  font-weight: var(--led-weight-strong);
}

.heading {
  margin-bottom: var(--led-space-2);
}

.selected {
  font-weight: var(--led-weight-strong);
}

.tiles {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(calc(var(--led-target) * 3), 1fr));
  gap: var(--led-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.effect {
  flex-direction: column;
  align-items: stretch;
  justify-content: flex-start;
  width: 100%;
  height: 100%;
  padding: var(--led-space-2);
  /* Keeps a focused tile clear of the sticky block above and the messages below. */
  scroll-margin-top: calc(var(--led-target) * 6);
  scroll-margin-bottom: var(--led-messages-max);
  background: var(--led-surface);
  text-align: start;
}

.effect[aria-pressed='true'] {
  border-color: var(--led-fill);
  border-width: var(--led-stroke-strong);
  font-weight: var(--led-weight-strong);
}

.effect .effect-preview {
  height: var(--led-space-4);
}

.name {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--led-space-2);
}

.check {
  display: inline-flex;
  flex: none;
  font-size: var(--led-icon);
}
</style>
