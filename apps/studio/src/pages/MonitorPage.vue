<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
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
const batches = useQuery<Batch[]>(() => path.value, undefined, ['capture'])
const batchId = computed(() => {
  const ids = batches.data ?? []
  const latestComplete = [...ids].reverse().find(batch => batch.complete) ?? ids.at(-1)
  return selectedBatchId.value || latestComplete?.batch_id || ''
})
const batchPath = computed(() => path.value && batchId.value && `${path.value}/${encodeURIComponent(batchId.value)}`)
const detail = useQuery<Batch & { photos: Photo[] }>(() => batchPath.value, undefined, [])
const fusionResults = useQuery<Page<Fusion>>(() => sessionId.value && batchId.value && getPath('/fusion/results', {
  session_id: sessionId.value, batch_id: batchId.value, page: 1, page_size: 1,
}), undefined, ['fusion'])

// 保存整批已就绪画面，刷新或切换批次期间继续显示，避免页面卸载塌缩和跨批次混用。
const displayed = shallowRef<{ detail: Batch & { photos: Photo[] }; fusion?: Fusion }>()

// 根据显示批次查找同批次融合结果，隔离独立请求返回顺序。
function getBatchFusion(batchIdValue: string, page?: Page<Fusion>) {
  return page?.items.find(item => item.batch_id === batchIdValue)
}

// 仅在详情与当前候选批次一致时整体替换快照，融合未到或缺失时先保留同批占位。
watch([() => detail.data, () => fusionResults.data], ([detailData, fusionPage]) => {
  if (!detailData || detailData.batch_id !== batchId.value) return
  displayed.value = {
    detail: detailData,
    fusion: getBatchFusion(detailData.batch_id, fusionPage),
  }
}, { immediate: true })

// 切换会话或候选批次清空时移除旧快照，避免残留上一会话或已清理批次画面。
watch(sessionId, () => { displayed.value = undefined })
watch(batchId, value => { if (!value) displayed.value = undefined })

// 列出当前显示批次中尚未到达的预期视角，用占位卡片保持网格高度。
const missingCameraIds = computed(() => {
  const detailData = displayed.value?.detail
  if (!detailData) return []
  const receivedCameraIds = new Set(detailData.photos.map(photo => photo.camera_id))
  return detailData.expected_camera_ids.filter(cameraId => !receivedCameraIds.has(cameraId))
})
const fusionEmptyMessage = computed(() => {
  const detailData = displayed.value?.detail
  if (!detailData) return ''
  return detailData.complete ? '当前批次暂无融合结果' : '当前批次视角尚未齐全，暂无融合结果'
})
</script>

<template>
  <QueryState :query="batches" :empty="!batches.data?.length ? '当前会话暂无同步批次' : ''" />
  <QueryState v-if="!displayed" :query="detail" />
  <p v-else-if="detail.error" class="error" role="alert">{{ detail.error }}（保留上次结果）</p>
  <template v-if="displayed">
    <div v-if="displayed.detail.photos.length || missingCameraIds.length" class="cameras">
      <PhotoCard v-for="photo in displayed.detail.photos" :key="photo.camera_id" :photo="photo" />
      <article v-for="cameraId in missingCameraIds" :key="`missing-${cameraId}`" class="panel camera-placeholder">
        <div class="row">
          <h2>{{ cameraId }}</h2>
          <span class="badge warn">等待上传</span>
        </div>
        <div class="placeholder-frame">等待该视角图片</div>
      </article>
    </div>
    <p v-else class="panel empty">当前批次尚未收到图片</p>
    <section v-if="displayed.fusion" class="panel heatmap-panel">
      <div class="row">
        <h2>俯视热力图</h2>
        <span class="badge ok">融合 {{ displayed.fusion.person_count }} 人</span>
      </div>
      <HeatmapChart :fusion="displayed.fusion" :regions="scene?.regions ?? []" :cameras="cameras" />
    </section>
    <section v-else class="panel heatmap-panel">
      <div class="row">
        <h2>俯视热力图</h2>
      </div>
      <div class="heatmap-placeholder">
        <QueryState :query="fusionResults" :empty="fusionEmptyMessage" />
      </div>
    </section>
  </template>
</template>

<style scoped>
.cameras { display: grid; gap: var(--gap); grid-template-columns: repeat(auto-fit, minmax(min(360px, 100%), 1fr)); }
.heatmap-panel { margin-top: var(--gap); }
.heatmap-placeholder { display: grid; place-items: center; min-height: 384px; }
.camera-placeholder { align-content: start; }
.placeholder-frame { display: grid; place-items: center; width: 100%; aspect-ratio: 16 / 9; border-radius: 9px; background: #eff4f8; color: var(--muted); }
</style>
