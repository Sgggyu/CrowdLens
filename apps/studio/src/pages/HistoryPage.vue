<script setup lang="ts">
import { computed } from 'vue'
import { formatTime, getPath } from '../api'
import { useQuery } from '../query'
import { openPage, sceneId, selectedSessionId } from '../store'
import type { Trends } from '../types'
import QueryState from '../components/QueryState.vue'
import TrendChart from '../components/TrendChart.vue'

const trends = useQuery<Trends>(() => getPath('/analytics/trends', {
  scene_id: sceneId.value, session_id: selectedSessionId.value, limit: 200,
}))
const summary = computed(() => trends.data?.summary)
const hasRegions = computed(() => trends.data?.items.some(item => item.region_stats.length))
</script>

<template>
  <p class="muted">在顶部筛选会话。下列统计涵盖{{ selectedSessionId || '全部会话' }}最近 200 个批次，断点表示缺少结果。</p>
  <QueryState :query="trends" :empty="!trends.data?.items.length ? '暂无可回放的批次' : ''" />
  <template v-if="trends.data?.items.length && summary">
    <div class="metrics">
      <div class="panel">批次总数<strong>{{ summary.batch_count }}</strong></div>
      <div class="panel">已融合批次<strong>{{ summary.fused_batch_count }}</strong></div>
      <div class="panel">告警批次<strong>{{ summary.alarm_count }}</strong></div>
      <div class="panel">最新融合人数<strong>{{ summary.latest_fused_person_count ?? '—' }}</strong></div>
    </div>
    <section class="panel">
      <h2>批次人数趋势</h2>
      <TrendChart :items="trends.data.items" />
    </section>
    <section v-if="hasRegions" class="panel">
      <h2>区域人数趋势</h2>
      <TrendChart regions :items="trends.data.items" />
    </section>
    <section class="panel">
      <h2>批次回放</h2>
      <div class="table-wrap">
        <table>
          <thead><tr><th>采集时间</th><th>会话 / 批次</th><th>已收 / 预期</th><th>缺失视角</th><th>融合人数</th><th>告警</th><th>回放</th></tr></thead>
          <tbody>
            <tr v-for="item in trends.data.items.slice().reverse()" :key="`${item.session_id}/${item.batch_id}`">
              <td>{{ formatTime(item.captured_at) }}</td>
              <td>{{ item.session_id }}<br />{{ item.batch_id }}</td>
              <td>{{ item.received_camera_ids.length }} / {{ item.expected_camera_ids.length }}</td>
              <td>{{ item.missing_camera_ids.join('、') || '—' }}</td>
              <td>{{ item.fused_person_count ?? '—' }}</td>
              <td>{{ item.alarm_status === 'active' ? '待确认' : item.alarm_status ? '已确认' : '—' }}</td>
              <td><div class="toolbar">
                <button class="link" @click="openPage('monitor', item)">监控</button>
                <button v-if="item.fusion_id" class="link" @click="openPage('heatmap', item)">热力图</button>
              </div></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>
