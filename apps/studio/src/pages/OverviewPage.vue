<script setup lang="ts">
import { computed } from 'vue'
import { formatTime, getJson, getPath } from '../api'
import { useQuery } from '../query'
import { cameras, openPage, sceneId, sessions } from '../store'
import type { Alarms, Batch, Fusion, Page, Photo, Trends } from '../types'
import Icon from '../components/Icon.vue'
import QueryState from '../components/QueryState.vue'
import FusionSummary from '../components/FusionSummary.vue'
import PhotoCard from '../components/PhotoCard.vue'
import TrendChart from '../components/TrendChart.vue'

const health = useQuery<{ status: string }>(() => '/health')
const latest = useQuery<Page<Fusion>>(() => getPath('/fusion/results', { scene_id: sceneId.value, page: 1, page_size: 1 }))
const trends = useQuery<Trends>(() => getPath('/analytics/trends', { scene_id: sceneId.value, limit: 12 }))
const alarms = useQuery<Alarms>(() => getPath('/alarms', { scene_id: sceneId.value, page: 1, page_size: 5 }))
const photos = useQuery<Page<Photo>>(() => getPath('/captures', { scene_id: sceneId.value, page: 1, page_size: 6 }))
const fusion = computed(() => latest.data?.items[0])

// 趋势接口的汇总只涵盖最近的窗口，场景总数按会话分别统计。
const total = useQuery<number>(() => JSON.stringify(sessions.value.map(s => s.session_id)), async (_, signal) => {
  const counts = await Promise.all(sessions.value.map(async session => {
    const batches = await getJson<Batch[]>(`/sessions/${encodeURIComponent(session.session_id)}/batches`, signal)
    return batches.length
  }))
  return counts.reduce((sum, count) => sum + count, 0)
})
const metrics = computed(() => [
  { name: '最新融合人数', value: fusion.value?.person_count, unit: '人', icon: 'people' },
  { name: '最新批次', value: trends.data?.items.at(-1)?.batch_id, icon: 'batch' },
  { name: '逻辑视角', value: cameras.value.length, unit: '个', icon: 'monitor' },
  { name: '活跃告警', value: alarms.data?.status_counts.active, unit: '条', icon: 'alarms' },
  { name: '批次总数', value: total.data, unit: '批', icon: 'heatmap' },
  { name: '服务状态', value: health.error ? '不可用' : health.data?.status === 'ok' ? '正常' : health.data?.status, icon: 'health' },
] as const)
</script>

<template>
  <section class="metrics">
    <div v-for="metric in metrics" :key="metric.icon" class="panel" :class="metric.icon">
      <div class="row"><span>{{ metric.name }}</span><Icon :name="metric.icon" /></div>
      <div class="value"><strong :title="String(metric.value ?? '')">{{ metric.value ?? '—' }}</strong>
        <small v-if="'unit' in metric && metric.value != null">{{ metric.unit }}</small>
      </div>
    </div>
  </section>
  <p v-if="health.error || total.error" class="error" role="alert">{{ health.error }} {{ total.error }}</p>
  <div class="columns dashboard">
    <section class="panel">
      <div class="row"><h2>人数趋势</h2><small>最近 12 个批次</small></div>
      <QueryState :query="trends" />
      <TrendChart v-if="trends.data" :items="trends.data.items" />
    </section>
    <section class="panel">
      <h2>最新融合摘要</h2>
      <QueryState :query="latest" :empty="!fusion ? '暂无融合结果' : ''" />
      <FusionSummary v-if="fusion" :fusion="fusion" show-link />
      <div v-for="region in fusion?.region_stats" :key="region.region_id" class="row muted">
        <span>{{ region.name || region.region_id }}</span><span>{{ region.mean_density_person_per_m2.toFixed(2) }} 人/m²</span>
      </div>
    </section>
    <section class="panel">
      <div class="row"><h2>最新采集画面</h2><button class="link" @click="openPage('monitor')">多视角监控 <Icon name="arrow" /></button></div>
      <QueryState :query="photos" :empty="!photos.data?.items.length ? '暂无采集图片' : ''" />
      <div class="previews">
        <PhotoCard v-for="photo in photos.data?.items" :key="photo.capture_id" :photo="photo" compact />
      </div>
    </section>
    <section class="panel">
      <div class="row"><h2>最新告警</h2><button class="link" @click="openPage('alarms')">全部告警 <Icon name="arrow" /></button></div>
      <QueryState :query="alarms" :empty="!alarms.data?.items.length ? '该场景暂无告警' : ''" />
      <article v-for="alarm in alarms.data?.items" :key="alarm.alarm_id" class="alert-item">
        <div class="row">
          <span class="badge" :class="alarm.level === 'critical' ? 'danger' : 'warn'">{{ alarm.level === 'critical' ? '严重' : '警告' }}</span>
          <strong>{{ alarm.person_count }} / {{ alarm.threshold }} 人</strong>
          <small>{{ alarm.status === 'active' ? '待确认' : '已确认' }}</small>
        </div>
        <div class="row muted"><span>{{ alarm.batch_id }}</span><time>{{ formatTime(alarm.created_at) }}</time></div>
      </article>
    </section>
  </div>
</template>

<style scoped>
.metrics { grid-template-columns: repeat(6, minmax(0, 1fr)); }
.metrics .row { color: var(--muted); font-size: 13px; gap: 3px; }
.metrics .icon { color: var(--primary); width: 20px; height: 20px; }
.value { display: flex; align-items: baseline; gap: 6px; min-height: 36px; }
.batch strong { font-size: 16px; align-self: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.people { background: radial-gradient(ellipse at 105% 120%, #199c89, transparent 60%), #006c62; border-color: transparent; }
.people, .people .row, .people small, .people .icon { color: white; }
.alarms strong, .alarms .icon { color: #b44225; }
.health strong { color: var(--primary); font-size: 22px; }
.dashboard { grid-template-columns: minmax(0, 1.95fr) minmax(305px, 1fr); }
.previews { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px 14px; }
.alert-item { display: grid; gap: 7px; }
.alert-item + .alert-item { border-top: 1px solid var(--border); padding-top: 14px; }
.alert-item strong { margin-right: auto; }
@media (max-width: 1220px) { .metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 860px) { .dashboard { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 590px) { .metrics, .previews { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
