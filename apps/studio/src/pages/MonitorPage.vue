<script setup lang="ts">
import { computed } from 'vue'
import { getPath } from '../api'
import { cameras, scene, selectedBatchId, selectedSessionId, sessions } from '../store'
import { useQuery } from '../query'
import type { Batch, Fusion, Page, Photo } from '../types'
import HeatmapChart from '../components/HeatmapChart.vue'
import PhotoCard from '../components/PhotoCard.vue'
import QueryState from '../components/QueryState.vue'

// 默认跟随最新完整批次，历史回放时使用明确指定的批次。
const sessionId = computed(() => selectedSessionId.value || [...sessions.value].sort((a, b) => b.expected_camera_ids.length - a.expected_camera_ids.length)[0]?.session_id || '')
const path = computed(() => sessionId.value && `/sessions/${encodeURIComponent(sessionId.value)}/batches`)
const batches = useQuery<Batch[]>(() => path.value)
const batchId = computed(() => {
  const ids = batches.data ?? []
  const latestComplete = [...ids].reverse().find(batch => batch.complete) ?? ids.at(-1)
  return selectedBatchId.value || latestComplete?.batch_id || ''
})
const batchPath = computed(() => path.value && batchId.value && `${path.value}/${encodeURIComponent(batchId.value)}`)
const detail = useQuery<Batch & { photos: Photo[] }>(() => batchPath.value)
const fusionResults = useQuery<Page<Fusion>>(() => sessionId.value && batchId.value && getPath('/fusion/results', {
  session_id: sessionId.value, batch_id: batchId.value, page: 1, page_size: 1,
}))
const fusion = computed(() => fusionResults.data?.items[0])
</script>

<template>
  <QueryState :query="batches" :empty="!batches.data?.length ? '当前会话暂无同步批次' : ''" />
  <QueryState :query="detail" />
  <template v-if="detail.data">
    <div v-if="detail.data.photos.length" class="cameras">
      <PhotoCard v-for="photo in detail.data.photos" :key="photo.capture_id" :photo="photo" />
    </div>
    <p v-else class="panel empty">当前批次尚未收到图片</p>
    <section v-if="fusion" class="panel heatmap-panel">
      <div class="row">
        <h2>俯视热力图</h2>
        <span class="badge ok">融合 {{ fusion.person_count }} 人</span>
      </div>
      <HeatmapChart :fusion="fusion" :regions="scene?.regions ?? []" :cameras="cameras" />
    </section>
    <section v-else class="panel">
      <QueryState :query="fusionResults" :empty="fusionResults.data && !fusionResults.data.items.length ? '当前批次暂无融合结果' : ''" />
    </section>
  </template>
</template>

<style scoped>
.cameras { display: grid; gap: var(--gap); grid-template-columns: repeat(auto-fit, minmax(min(360px, 100%), 1fr)); }
.heatmap-panel { margin-top: var(--gap); }
</style>
