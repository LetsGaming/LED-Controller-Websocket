import { computed, onUnmounted, ref, watch } from 'vue'
import { effectInfo } from './effectPreview'
import { useEffects } from '../state/effects'
import type { Freshness } from '../state/strips'
import { strings } from '../strings'

const MINUTE_MS = 60_000

interface Source {
  freshness: Freshness
  updatedAt: number | null
  on: boolean | undefined
  effect: string | null | undefined
}

/** The state of a strip as text, and whether the strip has a value to show at all. */
export function useStateLines(source: () => Source) {
  const now = ref(Date.now())
  const timer = setInterval(() => (now.value = Date.now()), MINUTE_MS / 2)
  onUnmounted(() => clearInterval(timer))

  const { effects, load } = useEffects()
  watch(
    () => source().effect,
    (effect) => effect && void load(),
    { immediate: true },
  )

  const powerText = (on: boolean | undefined, effect: Source['effect']) => {
    if (!on) return strings.off
    const spec = effects.value?.find(({ name }) => name === effect)
    if (!spec) return strings.on
    const { group, groupName, name } = effectInfo(spec)
    return strings.onWithEffect(group === 'Other' ? name : strings.selectedEffect(groupName, name))
  }

  const hasValue = computed(() => {
    const { freshness, updatedAt, on } = source()
    return freshness !== 'never' && updatedAt !== null && on !== undefined
  })

  const lines = computed(() => {
    const { freshness, updatedAt, on, effect } = source()
    const power = hasValue.value ? [powerText(on, effect)] : []
    if (freshness === 'never') return [strings.reading]
    if (freshness === 'failed') return [...power, strings.notResponding]
    if (freshness === 'stale' && updatedAt !== null) {
      // `now` can be older than the last read.
      const age = Math.max(now.value, updatedAt) - updatedAt
      return [...power, strings.updatedAgo(Math.floor(age / MINUTE_MS))]
    }
    return power
  })

  /** What assistive technology hears when the state changes. The age is left out: it changes every minute. */
  const announcement = computed(() => {
    const { freshness } = source()
    if (freshness === 'failed') return strings.notResponding
    return freshness === 'never' ? strings.reading : ''
  })

  return { hasValue, lines, announcement }
}
