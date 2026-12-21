<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  fetchCapture,
  fetchCaptureDetections,
  fetchCaptureImageBlob,
  fetchCaptures,
  triggerCaptureDetection,
} from '../api'

const captures = ref([])
const selectedCaptureId = ref('')
const followLatest = ref(true)
const captureDetail = ref(null)
const detections = ref([])
const imageUrl = ref('')
const loading = ref(false)
const detecting = ref(false)
const errorMessage = ref('')
const actionMessage = ref('')
let pollTimer = null
let loadedImageCaptureId = ''
let previousLatestCaptureId = ''

const selectedDetection = computed(() => {
  if (!detections.value.length) {
    return null
  }
  return detections.value[detections.value.length - 1]
})

const boxes = computed(() => selectedDetection.value?.boxes || [])

const imageWidth = computed(() => captureDetail.value?.image?.width || 1)
const imageHeight = computed(() => captureDetail.value?.image?.height || 1)

// 查询图片列表并按跟随最新策略切换选中项
async function refreshCaptureList() {
  const payload = await fetchCaptures(30)
  captures.value = payload.items || []
  const latestCaptureId = captures.value[0]?.capture_id || ''
  if (!selectedCaptureId.value) {
    if (latestCaptureId) {
      await selectCapture(latestCaptureId, true)
    }
    previousLatestCaptureId = latestCaptureId
    return
  }
  if (followLatest.value && latestCaptureId && latestCaptureId !== previousLatestCaptureId) {
    await selectCapture(latestCaptureId, true)
  }
  previousLatestCaptureId = latestCaptureId
}

// 加载选中图片的详情、检测结果与原图
async function loadSelectedCapture(forceReloadImage = false) {
  if (!selectedCaptureId.value) {
    captureDetail.value = null
    detections.value = []
    return
  }
  const captureId = selectedCaptureId.value
  try {
    const [detail, detectionList] = await Promise.all([
      fetchCapture(captureId),
      fetchCaptureDetections(captureId),
    ])
    if (selectedCaptureId.value !== captureId) {
      return
    }
    captureDetail.value = detail
    detections.value = detectionList
    if (forceReloadImage || loadedImageCaptureId !== captureId) {
      const newUrl = await fetchCaptureImageBlob(captureId)
      if (imageUrl.value) {
        URL.revokeObjectURL(imageUrl.value)
      }
      imageUrl.value = newUrl
      loadedImageCaptureId = captureId
    }
    errorMessage.value = ''
  } catch (error) {
    errorMessage.value = error.message
  }
}

// 选择图片并加载对应检测画面
async function selectCapture(captureId, keepFollowLatest = false) {
  if (!keepFollowLatest) {
    followLatest.value = false
  }
  if (selectedCaptureId.value === captureId) {
    await loadSelectedCapture()
    return
  }
  selectedCaptureId.value = captureId
  actionMessage.value = ''
  await loadSelectedCapture(true)
}

// 手动触发选中图片的单图检测
async function runDetection() {
  if (!selectedCaptureId.value || detecting.value) {
    return
  }
  detecting.value = true
  errorMessage.value = ''
  try {
    const result = await triggerCaptureDetection(selectedCaptureId.value)
    actionMessage.value = result.reused
      ? '已存在同模型同配置检测结果，直接复用'
      : `检测完成：${result.person_count} 人，耗时 ${result.inference_ms.toFixed(1)} ms`
    await loadSelectedCapture()
  } catch (error) {
    errorMessage.value = error.message
  } finally {
    detecting.value = false
  }
}

// 轮询图片列表与选中图片检测结果
async function pollOnce() {
  try {
    await refreshCaptureList()
    await loadSelectedCapture()
  } catch (error) {
    errorMessage.value = error.message
  }
}

// 设置关注最新图片开关
function toggleFollowLatest() {
  if (followLatest.value && captures.value.length) {
    selectCapture(captures.value[0].capture_id, true)
  }
}

watch(followLatest, () => {
  toggleFollowLatest()
})

onMounted(async () => {
  loading.value = true
  await pollOnce()
  loading.value = false
  pollTimer = setInterval(pollOnce, 2000)
})

onUnmounted(() => {
  if (pollTimer) {
    clearInterval(pollTimer)
  }
  if (imageUrl.value) {
    URL.revokeObjectURL(imageUrl.value)
  }
})
</script>

<template>
  <div class="detection-layout">
    <aside class="panel capture-list">
      <div class="list-header">
        <h2>最新上传</h2>
        <label class="follow-toggle">
          <input v-model="followLatest" type="checkbox" />
          跟随最新
        </label>
      </div>
      <div v-if="!captures.length" class="muted empty-tip">
        暂无上传图片，等待手机或模拟端上传。
      </div>
      <button
        v-for="capture in captures"
        :key="capture.capture_id"
        class="capture-item"
        :class="{ selected: capture.capture_id === selectedCaptureId }"
        @click="selectCapture(capture.capture_id)"
      >
        <div class="capture-item-title">
          <span class="badge">{{ capture.camera_id }}</span>
          <span class="mono">{{ capture.batch_id }}</span>
        </div>
        <div class="muted mono">{{ capture.capture_id }}</div>
        <div class="muted">{{ capture.received_at }}</div>
      </button>
    </aside>

    <section class="panel detection-panel">
      <div v-if="errorMessage" class="error-banner">{{ errorMessage }}</div>

      <div v-if="!captureDetail" class="muted empty-tip">
        {{ loading ? '加载中...' : '请选择左侧一张图片查看检测结果。' }}
      </div>

      <template v-else>
        <div class="detection-header">
          <div>
            <h2>检测画面</h2>
            <div class="muted mono">{{ captureDetail.capture_id }}</div>
          </div>
          <div class="detection-actions">
            <button :disabled="detecting" @click="runDetection">
              {{ detecting ? '检测中...' : '执行检测' }}
            </button>
          </div>
        </div>

        <div v-if="actionMessage" class="info-banner">{{ actionMessage }}</div>

        <div class="image-stage">
          <img v-if="imageUrl" :src="imageUrl" alt="上传原图" class="stage-image" />
          <svg
            v-if="imageUrl"
            class="box-overlay"
            :viewBox="`0 0 ${imageWidth} ${imageHeight}`"
            preserveAspectRatio="none"
          >
            <g v-for="(box, index) in boxes" :key="index">
              <rect
                :x="box.x1"
                :y="box.y1"
                :width="Math.max(1, box.x2 - box.x1)"
                :height="Math.max(1, box.y2 - box.y1)"
                fill="none"
                stroke="#e53935"
                stroke-width="4"
                vector-effect="non-scaling-stroke"
              />
              <text
                :x="box.x1"
                :y="Math.max(14, box.y1 - 6)"
                fill="#ffffff"
                stroke="#b71c1c"
                stroke-width="3"
                paint-order="stroke"
                font-size="16"
                font-weight="700"
              >
                {{ (box.confidence * 100).toFixed(0) }}%
              </text>
            </g>
          </svg>
        </div>

        <div class="summary-grid">
          <div class="summary-card">
            <div class="muted">检测人数</div>
            <div class="summary-value">{{ selectedDetection ? selectedDetection.person_count : '-' }}</div>
          </div>
          <div class="summary-card">
            <div class="muted">推理耗时</div>
            <div class="summary-value">
              {{ selectedDetection ? `${selectedDetection.inference_ms.toFixed(1)} ms` : '-' }}
            </div>
          </div>
          <div class="summary-card">
            <div class="muted">图片尺寸</div>
            <div class="summary-value">{{ imageWidth }} × {{ imageHeight }}</div>
          </div>
          <div class="summary-card">
            <div class="muted">检测状态</div>
            <div class="summary-value status-text">
              {{ selectedDetection ? '已入库' : '尚未检测' }}
            </div>
          </div>
        </div>

        <div class="detail-grid">
          <div>
            <h3>图片元数据</h3>
            <table>
              <tbody>
                <tr><th>相机</th><td>{{ captureDetail.camera_id }}</td></tr>
                <tr><th>会话</th><td>{{ captureDetail.session_id }}</td></tr>
                <tr><th>批次</th><td>{{ captureDetail.batch_id }}</td></tr>
                <tr><th>源帧</th><td>{{ captureDetail.source_frame_id || '-' }}</td></tr>
                <tr><th>采集时间</th><td>{{ captureDetail.captured_at }}</td></tr>
                <tr><th>接收时间</th><td>{{ captureDetail.received_at }}</td></tr>
                <tr><th>文件大小</th><td>{{ captureDetail.size_bytes }} 字节</td></tr>
                <tr><th>SHA-256</th><td class="mono">{{ captureDetail.sha256 }}</td></tr>
                <tr><th>对象 Key</th><td class="mono">{{ captureDetail.object_key }}</td></tr>
              </tbody>
            </table>
          </div>
          <div>
            <h3>检测结果</h3>
            <table v-if="selectedDetection">
              <tbody>
                <tr><th>检测 ID</th><td class="mono">{{ selectedDetection.detection_id }}</td></tr>
                <tr><th>模型版本</th><td class="mono">{{ selectedDetection.model_version }}</td></tr>
                <tr><th>配置摘要</th><td class="mono">{{ selectedDetection.config_hash }}</td></tr>
                <tr><th>推理参数</th><td class="mono">{{ JSON.stringify(selectedDetection.inference_config) }}</td></tr>
                <tr><th>入库时间</th><td>{{ selectedDetection.created_at }}</td></tr>
              </tbody>
            </table>
            <div v-else class="muted empty-tip">点击“执行检测”生成该图片的检测结果。</div>
          </div>
        </div>
      </template>
    </section>
  </div>
</template>

<style scoped>
.detection-layout {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  gap: 16px;
}

@media (max-width: 900px) {
  .detection-layout {
    grid-template-columns: 1fr;
  }
}

.capture-list {
  max-height: calc(100vh - 170px);
  overflow-y: auto;
}

.list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.list-header h2,
.detection-header h2 {
  margin: 0;
  font-size: 16px;
}

.follow-toggle {
  display: flex;
  gap: 4px;
  align-items: center;
  color: #3c4b5a;
  cursor: pointer;
}

.capture-item {
  display: block;
  width: 100%;
  text-align: left;
  background: #ffffff;
  color: #17202a;
  border: 1px solid var(--border);
  margin-bottom: 8px;
  padding: 8px;
}

.capture-item.selected {
  border-color: var(--primary);
  background: #eaf2fb;
}

.capture-item-title {
  display: flex;
  justify-content: space-between;
  gap: 6px;
  align-items: center;
  margin-bottom: 4px;
}

.detection-panel {
  min-width: 0;
}

.detection-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.detection-actions {
  display: flex;
  gap: 8px;
}

.info-banner {
  background: #e8f4ec;
  border: 1px solid #7fb894;
  color: #14532d;
  padding: 8px 12px;
  border-radius: 4px;
  margin-bottom: 10px;
}

.image-stage {
  position: relative;
  max-width: 100%;
  border: 1px solid var(--border);
  background: #101418;
  border-radius: 4px;
  overflow: hidden;
  line-height: 0;
}

.stage-image {
  display: block;
  width: 100%;
  height: auto;
}

.box-overlay {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
  margin: 12px 0;
}

.summary-card {
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 10px;
  background: #f8fafc;
}

.summary-value {
  font-size: 20px;
  font-weight: 700;
  margin-top: 4px;
}

.status-text {
  font-size: 16px;
  color: var(--ok);
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
}

.detail-grid h3 {
  margin: 4px 0 8px;
  font-size: 15px;
}

.empty-tip {
  padding: 12px 0;
}
</style>
