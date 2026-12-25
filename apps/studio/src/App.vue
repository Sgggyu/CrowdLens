<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import { sendJson } from './api'
import Icon from './components/Icon.vue'
import { useLiveUpdates } from './live'
import { refreshPage, useAction } from './query'
import { page, pages, scene, sceneId, sessions, selectedSessionId, selectSession, selectScene, openPage, useCatalog } from './store'
import type { ClearBatchesResult } from './types'

const views = {
  overview: defineAsyncComponent(() => import('./pages/OverviewPage.vue')),
  monitor: defineAsyncComponent(() => import('./pages/MonitorPage.vue')),
  scenes: defineAsyncComponent(() => import('./pages/ScenePage.vue')),
  history: defineAsyncComponent(() => import('./pages/HistoryPage.vue')),
  alarms: defineAsyncComponent(() => import('./pages/AlarmPage.vue')),
  devices: defineAsyncComponent(() => import('./pages/DevicePage.vue')),
}
const { scenes, sessionList, cameraList } = useCatalog()
const status = useLiveUpdates()
const errors = computed(() => [scenes.error, sessionList.error, cameraList.error].filter(Boolean))
const { busy: clearBusy, error: clearError, message: clearMessage, submitAction: submitClearAction } = useAction()

// 确认后清理当前会话的全部批次及关联数据。
function clearSessionBatches() {
  const sessionId = selectedSessionId.value
  if (!sessionId) return
  const confirmed = window.confirm(`确认清理会话 ${sessionId} 的全部批次、图片、检测、融合与告警记录？`)
  if (!confirmed) return
  submitClearAction(async () => {
    const result = await sendJson<ClearBatchesResult>(`/sessions/${encodeURIComponent(sessionId)}/batches`, 'DELETE')
    selectSession(sessionId)
    return `已清理 ${result.deleted_batches} 个批次、${result.deleted_photos} 张图片`
  })
}
</script>

<template>
  <div class="shell">
    <aside>
      <div class="brand">
        <svg width="38" height="38" viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="12" fill="#00766b" />
          <path d="M9 16v-4a3 3 0 0 1 3-3h4m8 0h4a3 3 0 0 1 3 3v4m0 8v4a3 3 0 0 1-3 3h-4m-8 0h-4a3 3 0 0 1-3-3v-4" stroke="white" stroke-width="2.5" stroke-linecap="round" />
          <circle cx="20" cy="20" r="6" fill="#99f6d7" /><circle cx="20" cy="20" r="2.6" fill="#00685e" />
        </svg>
        <strong>CrowdLens<span>STUDIO</span></strong>
      </div>
      <nav aria-label="主导航">
        <button v-for="(label, key) in pages" :key="key" :aria-current="page === key ? 'page' : undefined" @click="openPage(key)">
          <Icon :name="key" />{{ label }}
        </button>
      </nav>
    </aside>
    <div class="workspace">
      <header class="topbar">
        <label><Icon name="location" />场景
          <select :value="sceneId" :disabled="!scenes.data?.length" @change="selectScene(scenes.data?.find(s => s.scene_id === ($event.target as HTMLSelectElement).value))">
            <option v-if="!scenes.data?.length" value="">{{ scenes.loading ? '加载中…' : '暂无场景' }}</option>
            <option v-for="item in scenes.data" :key="item.scene_id" :value="item.scene_id">{{ item.name }} · {{ item.scene_id }}</option>
          </select>
        </label>
        <label title="用于多视角监控与历史分析"><Icon name="batch" />会话
          <select :disabled="!sessions.length" :value="selectedSessionId" @change="selectSession(($event.target as HTMLSelectElement).value)">
            <option value="">{{ !sessions.length ? (sessionList.loading ? '加载会话…' : '暂无会话') : page === 'monitor' ? `最新 · ${sessions.at(-1)?.session_id}` : '全部会话' }}</option>
            <option v-for="item in sessions" :key="item.session_id" :value="item.session_id">{{ item.session_id }} · {{ item.name }}</option>
          </select>
        </label>
        <div class="toolbar">
          <span class="connection" :class="{ connected: status === '实时连接' }" role="status">{{ status }}</span>
          <button class="secondary" :disabled="!selectedSessionId || clearBusy" title="清理当前会话的全部批次、图片、检测、融合与告警记录" aria-label="清理当前会话批次" @click="clearSessionBatches"><Icon name="batch" />{{ clearBusy ? '清理中…' : '清理批次' }}</button>
          <button class="secondary" @click="refreshPage()"><Icon name="refresh" />刷新</button>
        </div>
      </header>
      <main class="stack">
        <div class="row"><h1>{{ pages[page] }}</h1><small v-if="scenes.loading" role="status">同步中…</small></div>
        <p v-for="error in errors" :key="error" class="error" role="alert">{{ error }}</p>
        <p v-if="clearError" class="error" role="alert">{{ clearError }}</p>
        <p v-if="clearMessage" class="success" role="status">{{ clearMessage }}</p>
        <component :is="views[page]" v-if="scene || page === 'scenes'" :key="sceneId" />
        <section v-else-if="!scenes.error" class="panel empty">
          <p v-if="scenes.loading">正在读取场景…</p>
          <template v-else>还没有场景。<button class="link" @click="openPage('scenes')">新建场景 <Icon name="arrow" /></button></template>
        </section>
      </main>
    </div>
  </div>
</template>

<style scoped>
.shell { display: grid; grid-template-columns: 206px minmax(0, 1fr); min-height: 100vh; }
aside { background: white; border-right: 1px solid var(--border); position: sticky; top: 0; height: 100vh; }
.brand, .topbar, .topbar label, .connection { display: flex; align-items: center; gap: 10px; }
.brand { padding: 0 22px; height: 80px; font-size: 19px; letter-spacing: -.7px; }
.brand span { display: block; font-size: 10px; color: var(--primary); letter-spacing: 3px; }
nav { padding: 16px 12px; display: grid; gap: 6px; }
nav button { justify-content: flex-start; padding: 13px 18px; gap: 14px; border: 0; color: #455568; background: transparent; font-weight: 500; font-size: 15px; }
nav button:hover { background: #f2f7f8; }
nav [aria-current] { color: var(--primary); background: #def4ef; font-weight: 700; }
.topbar { background: white; border-bottom: 1px solid var(--border); padding: 16px 2.5vw; min-height: 74px; gap: 24px; flex-wrap: wrap; }
.topbar label { flex-direction: row; min-width: 0; white-space: nowrap; }
.topbar select { width: min(18vw, 260px); }
.topbar .toolbar { margin-left: auto; gap: 20px; }
.connection { color: #8e490a; font-size: 13px; }
.connection.connected { color: var(--primary); }
.connection::before { content: ''; width: 7px; height: 7px; border-radius: 50%; background: currentColor; box-shadow: 0 0 0 4px #e9f5f3; }
main { margin: 0 auto; padding: 24px 2.5vw 42px; max-width: 1820px; }
@media (max-width: 1060px) {
  .shell { display: block; }
  aside { position: static; height: auto; border: none; }
  .brand { height: 64px; }
  nav { display: flex; overflow: auto; padding: 4px 14px 12px; }
  nav button { padding: 10px; gap: 8px; }
  .topbar .toolbar { position: absolute; top: 12px; right: 16px; }
  .topbar { gap: 12px; padding: 10px 16px; }
  .topbar label { flex: 1; }
  .topbar select { flex: 1; min-width: 0; }
  main { padding: 16px; }
}
@media (max-width: 590px) {
  .topbar label { flex-basis: 100%; }
  .topbar .toolbar { gap: 10px; }
  .brand { padding: 0 12px; font-size: 16px; gap: 6px; }
  .brand svg { width: 30px; }
  .topbar button { padding: 8px; font-size: 0; gap: 0; }
  .topbar button svg { width: 18px; height: 18px; }
}
</style>
