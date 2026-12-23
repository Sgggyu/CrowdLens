<script setup lang="ts">
import { computed } from 'vue'
import { formatTime, sendJson } from '../api'
import { useAction, useQuery } from '../query'
import { openPage } from '../store'
import type { Detection, Photo } from '../types'
import CaptureImage from './CaptureImage.vue'
import QueryState from './QueryState.vue'

const props = defineProps<{ photo: Photo; compact?: boolean }>()
const path = computed(() => `/captures/${encodeURIComponent(props.photo.capture_id)}/detections`)
const results = useQuery<Detection[]>(() => path.value)
const latest = computed(() => results.data?.at(-1))
const { busy, error, message, submitAction } = useAction()

// 手动请求检测，区分新计算和服务端复用。
function detectPhoto() {
  submitAction(async () => {
    const result = await sendJson<Detection>(path.value, 'POST')
    results.data = [result]
    return result.reused ? '已复用相同模型与配置的检测结果' : '检测完成'
  })
}
</script>

<template>
  <article :class="compact ? 'preview' : 'panel'">
    <div v-if="!compact" class="row">
      <h2>{{ photo.camera_id }}</h2>
      <button class="secondary" :disabled="busy" @click="detectPhoto">{{ busy ? '检测中…' : '重新检测' }}</button>
    </div>
    <CaptureImage :photo="photo" :detection="compact ? undefined : latest" />
    <div class="row">
      <button v-if="compact" class="link" @click="openPage('monitor', photo)">{{ photo.camera_id }}</button>
      <strong v-else>单图人数</strong>
      <span class="badge" v-if="latest">{{ latest.person_count }} 人</span>
      <small v-else-if="results.data">尚未检测</small>
    </div>
    <small v-if="compact">{{ photo.batch_id }}</small>
    <dl v-else class="facts">
      <dt>检测模型</dt><dd>{{ latest?.model_version ?? '—' }}</dd>
      <dt>推理耗时</dt><dd>{{ latest ? `${latest.inference_ms.toFixed(1)} ms` : '—' }}</dd>
      <dt>采集时间</dt><dd>{{ formatTime(photo.captured_at) }}</dd>
      <dt>标定版本</dt><dd>{{ photo.calibration_id || '未标定' }}</dd>
      <dt>原图尺寸</dt><dd>{{ photo.image.width }} × {{ photo.image.height }} px</dd>
    </dl>
    <QueryState :query="results" />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="message" class="success" role="status">{{ message }}</p>
  </article>
</template>

<style scoped>
.preview { min-width: 0; }
.preview .row { margin-top: 5px; gap: 4px; }
.preview button { white-space: normal; overflow-wrap: anywhere; }
</style>
