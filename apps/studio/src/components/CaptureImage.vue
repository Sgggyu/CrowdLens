<script setup lang="ts">
import { ref, watch } from 'vue'
import { getErrorMessage, getImage } from '../api'
import type { Detection, Photo } from '../types'

const props = defineProps<{ photo: Photo; detection?: Detection }>()
const url = ref('')
const error = ref('')
const retry = ref(0)

// 图片仅在采集 ID 变化或手动重试时重新下载。
watch([() => props.photo.capture_id, retry], async ([id], _, onCleanup) => {
  const controller = new AbortController()
  error.value = ''
  onCleanup(() => {
    controller.abort()
    if (url.value) URL.revokeObjectURL(url.value)
    url.value = ''
  })

  // 仅为仍然可见的图片分配本地地址。
  try {
    const blob = await getImage(id, controller.signal)
    if (!controller.signal.aborted) url.value = URL.createObjectURL(blob)
  } catch (reason) {
    if (!controller.signal.aborted) error.value = getErrorMessage(reason)
  }
}, { immediate: true })
</script>

<template>
  <figure :style="{ aspectRatio: `${photo.image.width}/${photo.image.height}` }">
    <div v-if="error" class="error" role="alert">{{ error }} <button class="link" @click.stop="retry++">重试</button></div>
    <template v-else-if="url">
      <img :src="url" :alt="`${photo.camera_id} · ${photo.batch_id} 原图`" @error="error = '原图解码失败'" />
      <svg v-if="detection" :viewBox="`0 0 ${photo.image.width} ${photo.image.height}`" preserveAspectRatio="none">
        <rect v-for="(box, index) in detection.boxes" :key="index" :x="box.x1" :y="box.y1"
          :width="box.x2-box.x1" :height="box.y2-box.y1" fill="none" stroke="#ff394c" stroke-width="2" vector-effect="non-scaling-stroke">
          <title>置信度 {{ (box.confidence * 100).toFixed(1) }}%</title>
        </rect>
      </svg>
    </template>
    <span v-else>正在加载图片…</span>
  </figure>
</template>

<style scoped>
figure { display: grid; place-items: center; position: relative; overflow: auto; border-radius: 9px; background: #eff4f8; color: var(--muted); width: 100%; }
img { display: block; width: 100%; height: auto; }
svg { position: absolute; inset: 0; width: 100%; height: 100%; }
</style>
