<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  fetchCaptures,
  fetchDetections,
  fetchSessionBatches,
} from '../api'

const captures = ref([])
const photoTotal = ref(0)
const detections = ref([])
const detectionTotal = ref(0)
const batches = ref([])
const errorMessage = ref('')
const lastUpdatedAt = ref('')
let pollTimer = null

const recentPhotos = computed(() =>
  [...captures.value].sort((left, right) =>
    right.received_at.localeCompare(left.received_at),
  ),
)

const batchesByNewest = computed(() => batches.value.slice(0, 30))

// 从图片记录中提取会话并查询批次完整性
async function loadBatchesForCaptures(captureItems) {
  const sessionIds = [...new Set(captureItems.map((item) => item.session_id))].slice(0, 3)
  const batchItems = []
  for (const sessionId of sessionIds) {
    try {
      const sessionBatches = await fetchSessionBatches(sessionId)
      for (const batch of sessionBatches) {
        batchItems.push(batch)
      }
    } catch (error) {
      if (error.status !== 404) {
        throw error
      }
    }
  }
  batchItems.sort((left, right) =>
    String(right.created_at).localeCompare(String(left.created_at)),
  )
  batches.value = batchItems
}

// 轮询数据库中的图片、检测结果与批次插入记录
async function refreshAll() {
  try {
    const [capturePayload, detectionPayload] = await Promise.all([
      fetchCaptures(50),
      fetchDetections(50),
    ])
    captures.value = capturePayload.items || []
    photoTotal.value = capturePayload.total || 0
    detections.value = detectionPayload.items || []
    detectionTotal.value = detectionPayload.total || 0
    await loadBatchesForCaptures(captures.value)
    lastUpdatedAt.value = new Date().toLocaleTimeString()
    errorMessage.value = ''
  } catch (error) {
    errorMessage.value = error.message
  }
}

// 格式化短哈希便于列表展示
function shortHash(value, length = 12) {
  if (!value) {
    return '-'
  }
  return value.length > length ? `${value.slice(0, length)}...` : value
}

onMounted(async () => {
  await refreshAll()
  pollTimer = setInterval(refreshAll, 2000)
})

onUnmounted(() => {
  if (pollTimer) {
    clearInterval(pollTimer)
  }
})
</script>

<template>
  <div class="log-layout">
    <div v-if="errorMessage" class="error-banner">{{ errorMessage }}</div>

    <div class="stats-row">
      <div class="panel stat-card">
        <div class="muted">photo 表记录总数</div>
        <div class="stat-value">{{ photoTotal }}</div>
      </div>
      <div class="panel stat-card">
        <div class="muted">detection_result 表记录总数</div>
        <div class="stat-value">{{ detectionTotal }}</div>
      </div>
      <div class="panel stat-card">
        <div class="muted">最近轮询时间</div>
        <div class="stat-value small">{{ lastUpdatedAt || '-' }}</div>
      </div>
    </div>

    <section class="panel log-section">
      <h2>photo 表插入记录（最新 50 条）</h2>
      <p class="muted">每收到一张上传图片写入一行，含原图对象 Key 与 SHA-256；可按插入时间核对落库。</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>接收时间</th>
              <th>capture_id</th>
              <th>camera_id</th>
              <th>session / batch</th>
              <th>尺寸</th>
              <th>大小(字节)</th>
              <th>SHA-256</th>
              <th>object_key</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="photo in recentPhotos" :key="photo.capture_id">
              <td class="mono">{{ photo.received_at }}</td>
              <td class="mono">{{ photo.capture_id }}</td>
              <td>{{ photo.camera_id }}</td>
              <td class="mono">{{ photo.session_id }} / {{ photo.batch_id }}</td>
              <td>{{ photo.image.width }}×{{ photo.image.height }}</td>
              <td>{{ photo.size_bytes }}</td>
              <td class="mono" :title="photo.sha256">{{ shortHash(photo.sha256) }}</td>
              <td class="mono">{{ photo.object_key }}</td>
            </tr>
            <tr v-if="!recentPhotos.length">
              <td colspan="8" class="muted">暂无入库图片记录。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel log-section">
      <h2>detection_result 表插入记录（最新 50 条）</h2>
      <p class="muted">检测成功后写入一行，记录人数、检测框数量对应关系、模型版本与配置摘要。</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>写入时间</th>
              <th>detection_id</th>
              <th>capture_id</th>
              <th>person_count</th>
              <th>inference_ms</th>
              <th>model_version</th>
              <th>config_hash</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="detection in detections" :key="detection.detection_id">
              <td class="mono">{{ detection.created_at }}</td>
              <td class="mono">{{ detection.detection_id }}</td>
              <td class="mono">{{ detection.capture_id }}</td>
              <td>{{ detection.person_count }}</td>
              <td>{{ detection.inference_ms.toFixed(1) }}</td>
              <td class="mono" :title="detection.model_version">{{ shortHash(detection.model_version, 24) }}</td>
              <td class="mono" :title="detection.config_hash">{{ shortHash(detection.config_hash) }}</td>
            </tr>
            <tr v-if="!detections.length">
              <td colspan="7" class="muted">暂无检测结果入库记录。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel log-section">
      <h2>capture_batch 批次记录（最新 30 条）</h2>
      <p class="muted">上传图片时自动创建或更新同步批次，completed 状态表示预期视角已到齐。</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>created_at</th>
              <th>session_id</th>
              <th>batch_id</th>
              <th>sequence</th>
              <th>status</th>
              <th>received / expected</th>
              <th>missing</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="batch in batchesByNewest" :key="`${batch.session_id}/${batch.batch_id}`">
              <td class="mono">{{ batch.created_at }}</td>
              <td class="mono">{{ batch.session_id }}</td>
              <td class="mono">{{ batch.batch_id }}</td>
              <td>{{ batch.sequence }}</td>
              <td>
                <span class="badge" :class="{ ok: batch.complete }">
                  {{ batch.complete ? 'complete' : 'pending' }}
                </span>
              </td>
              <td>{{ batch.received_camera_ids.length }} / {{ batch.expected_camera_ids.length }}</td>
              <td>{{ batch.missing_camera_ids.join(', ') || '-' }}</td>
            </tr>
            <tr v-if="!batchesByNewest.length">
              <td colspan="7" class="muted">暂无批次记录。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.log-layout {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.stats-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
}

.stat-value {
  font-size: 24px;
  font-weight: 700;
  margin-top: 4px;
}

.stat-value.small {
  font-size: 18px;
}

.log-section h2 {
  margin: 0 0 4px;
  font-size: 16px;
}

.log-section p {
  margin: 0 0 10px;
}

.table-wrap {
  overflow-x: auto;
}

td,
th {
  font-size: 13px;
}
</style>
