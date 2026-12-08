<template>
  <canvas ref="canvas" class="effect-preview" :width="PREVIEW_PIXELS * PIXEL" :height="PIXEL" aria-hidden="true" />
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { cssColor } from '../lib/color'
import { frame, PREVIEW_PIXELS } from '../lib/effectPreview'
import { joinPreviewLoop } from '../lib/previewLoop'

const props = defineProps<{ effect: string; params: Record<string, unknown> }>()

const PIXEL = 10
// A moment at which no effect is dark.
const STILL_SECONDS = 1.25

const canvas = ref<HTMLCanvasElement>()
let context: CanvasRenderingContext2D | null = null
let leave: (() => void) | undefined
let observer: IntersectionObserver | undefined

function animate(visible: boolean): void {
  if (!visible) {
    leave?.()
    leave = undefined
  } else {
    leave ??= joinPreviewLoop(draw)
  }
}

function draw(seconds: number): void {
  if (!context) return
  context.fillStyle = cssColor([0, 0, 0])
  context.fillRect(0, 0, PREVIEW_PIXELS * PIXEL, PIXEL)
  const pixels = frame(props.effect, seconds, props.params)
  for (const [index, rgb] of pixels.entries()) {
    context.fillStyle = cssColor(rgb)
    context.fillRect(index * PIXEL + 1, 0, PIXEL - 2, PIXEL)
  }
}

onMounted(() => {
  context = canvas.value!.getContext('2d')
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    draw(STILL_SECONDS)
    watch(
      () => [props.effect, props.params],
      () => draw(STILL_SECONDS),
    )
  } else if (typeof IntersectionObserver === 'undefined') {
    animate(true)
  } else {
    observer = new IntersectionObserver((entries) => animate(entries[entries.length - 1].isIntersecting))
    observer.observe(canvas.value!)
  }
})

onUnmounted(() => {
  observer?.disconnect()
  animate(false)
})
</script>

<style scoped>
.effect-preview {
  display: block;
  width: 100%;
  border-radius: var(--led-radius-control);
}
</style>
