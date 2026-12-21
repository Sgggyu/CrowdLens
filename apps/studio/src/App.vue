<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import DetectionView from './components/DetectionView.vue'
import InsertLogView from './components/InsertLogView.vue'
import { fetchHealth } from './api'

const activeTab = ref('detection')
const healthText = ref('检查中...')
const healthOk = ref(false)
let healthTimer = null

// 轮询服务健康状态
async function refreshHealth() {
  try {
    const health = await fetchHealth()
    healthOk.value = health.status === 'ok'
    healthText.value = `服务正常 · Bucket: ${health.storage_bucket}`
  } catch (error) {
    healthOk.value = false
    healthText.value = `服务不可用: ${error.message}`
  }
}

onMounted(() => {
  refreshHealth()
  healthTimer = setInterval(refreshHealth, 5000)
})

onUnmounted(() => {
  if (healthTimer) {
    clearInterval(healthTimer)
  }
})
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div>
        <h1>CrowdLens Studio Demo</h1>
        <p class="muted">阶段二演示：手机上传图片 → MinIO 存储 / SQLite 入库 → YOLOv8n 检测框展示</p>
      </div>
      <span class="badge" :class="{ ok: healthOk, danger: !healthOk }">{{ healthText }}</span>
    </header>

    <nav class="tab-bar">
      <button
        class="tab-button"
        :class="{ active: activeTab === 'detection' }"
        @click="activeTab = 'detection'"
      >
        检测画面
      </button>
      <button
        class="tab-button"
        :class="{ active: activeTab === 'insertLog' }"
        @click="activeTab = 'insertLog'"
      >
        数据写入日志
      </button>
    </nav>

    <main class="app-main">
      <DetectionView v-if="activeTab === 'detection'" />
      <InsertLogView v-else />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
}

.app-header {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
  align-items: center;
  padding: 14px 20px;
  background: #ffffff;
  border-bottom: 1px solid var(--border);
}

.app-header h1 {
  margin: 0 0 4px;
  font-size: 20px;
}

.app-header p {
  margin: 0;
}

.app-main {
  padding: 16px 20px 32px;
  max-width: 1400px;
  margin: 0 auto;
}
</style>
