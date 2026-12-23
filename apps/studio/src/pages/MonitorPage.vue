<script setup lang="ts">
import { computed } from 'vue'
import { selectedBatchId, selectedSessionId, sessions } from '../store'
import { useQuery } from '../query'
import type { Batch, Photo } from '../types'
import PhotoCard from '../components/PhotoCard.vue'
import QueryState from '../components/QueryState.vue'
import BatchFusion from '../components/BatchFusion.vue'

// 空选择跟随最新会话与最大序号，历史回放保留明确指定的批次。
const sessionId = computed(() => selectedSessionId.value || [...sessions.value].sort((a, b) => b.expected_camera_ids.length - a.expected_camera_ids.length)[0]?.session_id || '')
const path = computed(() => sessionId.value && `/sessions/${encodeURIComponent(sessionId.value)}/batches`)
const batches = useQuery<Batch[]>(() => path.value)
const batchId = computed(() => selectedBatchId.value || batches.data?.at(-1)?.batch_id || '')
const batchPath = computed(() => path.value && batchId.value && `${path.value}/${encodeURIComponent(batchId.value)}`)
const detail = useQuery<Batch & { photos: Photo[] }>(() => batchPath.value)
</script>

<template>
  <section class="panel">
    <div class="row">
      <div class="toolbar">
        <label>同步批次
          <select v-model="selectedBatchId" :disabled="!batches.data?.length">
            <option value="">跟随最新批次</option>
            <option v-for="batch in batches.data?.slice().reverse()" :key="batch.batch_id" :value="batch.batch_id">
              #{{ batch.sequence }} · {{ batch.batch_id }}
            </option>
          </select>
        </label>
      </div>
      <small>在顶部选择会话 · {{ sessionId || '暂无会话' }}</small>
    </div>
    <QueryState :query="batches" :empty="!batches.data?.length ? '当前会话暂无同步批次' : ''" />
    <QueryState :query="detail" />
  </section>
  <template v-if="detail.data">
    <div class="columns">
      <section class="panel">
        <div class="row">
          <h2>{{ detail.data.batch_id }}</h2>
          <span class="badge" :class="detail.data.complete ? 'ok' : 'warn'">{{ detail.data.complete ? '视角完整' : '视角未齐' }}</span>
        </div>
        <dl class="facts">
          <dt>批次状态</dt><dd>{{ detail.data.status }}</dd>
          <dt>预期视角 ({{ detail.data.expected_camera_ids.length }})</dt><dd>{{ detail.data.expected_camera_ids.join('、') || '未配置' }}</dd>
          <dt>已接收 ({{ detail.data.received_camera_ids.length }})</dt><dd>{{ detail.data.received_camera_ids.join('、') || '无' }}</dd>
          <dt>缺失视角</dt><dd>{{ detail.data.missing_camera_ids.join('、') || '无' }}</dd>
        </dl>
      </section>
      <BatchFusion :key="batchPath" :batch="detail.data" :path="batchPath" />
    </div>
    <div v-if="detail.data.photos.length" class="cameras">
      <PhotoCard v-for="photo in detail.data.photos" :key="photo.capture_id" :photo="photo" />
    </div>
    <p v-else class="panel empty">当前批次尚未收到图片</p>
  </template>
</template>

<style scoped>
.cameras { display: grid; gap: var(--gap); grid-template-columns: repeat(auto-fit, minmax(min(360px, 100%), 1fr)); }
</style>
