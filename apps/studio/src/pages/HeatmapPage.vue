<script setup lang="ts">
import { computed, watch } from 'vue'
import { getPath } from '../api'
import { useQuery } from '../query'
import { cameras, scene, sceneId, selectedBatchId, selectedFusionId, selectedSessionId } from '../store'
import type { Fusion, Page } from '../types'
import QueryState from '../components/QueryState.vue'
import HeatmapChart from '../components/HeatmapChart.vue'

const resultList = useQuery<Page<Fusion>>(() => getPath('/fusion/results', {
  scene_id: sceneId.value, session_id: selectedSessionId.value, page: 1, page_size: 50,
}))
const results = computed(() => resultList.data?.items ?? [])
const selected = computed(() => {
  if (selectedFusionId.value) return results.value.find(item => item.fusion_id === selectedFusionId.value)
  if (selectedBatchId.value) return results.value.find(item => item.session_id === selectedSessionId.value && item.batch_id === selectedBatchId.value)
  return results.value.at(0)
})
const detail = useQuery<Fusion>(() => selected.value ? `/fusion/results/${encodeURIComponent(selected.value.fusion_id)}` : '')

// 首次载入时绑定默认结果，切换列表项后清除批次回放过滤。
watch(results, list => {
  if (!list.length) return
  if (!selectedFusionId.value && !selectedBatchId.value) selectedFusionId.value = list[0].fusion_id
  else if (selectedFusionId.value && !list.some(item => item.fusion_id === selectedFusionId.value)) selectedFusionId.value = list[0].fusion_id
})
function selectResult(id: string) {
  const result = results.value.find(item => item.fusion_id === id)
  selectedFusionId.value = id
  selectedBatchId.value = ''
  selectedSessionId.value = result?.session_id ?? ''
}
const integral = computed(() => {
  const grid = detail.data?.density_grid
  if (!grid) return null
  return grid.values.flat().reduce((sum, value) => sum + value, 0) * grid.cell_size_m ** 2
})
</script>

<template>
  <section class="panel">
    <label>融合结果
      <select :value="selected?.fusion_id ?? ''" @change="selectResult(($event.target as HTMLSelectElement).value)">
        <option v-for="result in results" :key="result.fusion_id" :value="result.fusion_id">{{ result.session_id }} / {{ result.batch_id }} · {{ result.created_at }}</option>
      </select>
    </label>
    <QueryState :query="resultList" :empty="!results.length ? '该场景尚无融合结果' : ''" />
    <QueryState :query="detail" :empty="detail.data && !detail.data.density_grid ? '该融合结果没有密度网格' : ''" />
  </section>
  <template v-if="detail.data?.density_grid">
    <div class="metrics">
      <section class="panel">融合人数<strong>{{ detail.data.person_count }} 人</strong></section>
      <section class="panel">融合批次<strong>{{ detail.data.batch_id }}</strong></section>
      <section class="panel">算法版本<strong>{{ detail.data.algorithm_version }}</strong></section>
      <section class="panel">有效视角<strong>{{ detail.data.metadata.valid_camera_ids?.join('、') || '—' }}</strong></section>
      <section class="panel">密度积分<strong>{{ integral?.toFixed(3) }} 人</strong>
        <small>{{ integral != null && Math.abs(integral - detail.data.person_count) < 0.02 ? '与融合人数一致' : '与融合人数有差异' }}</small></section>
    </div>
    <section class="panel">
      <div class="row"><h2>地面密度分布</h2><span class="badge">{{ detail.data.density_grid.unit }}</span></div>
      <p class="muted">横轴为场景 Y（m），纵轴为 X（m），格点坐标为单元格中心；颜色越深表示该网格人群密度越高。</p>
      <HeatmapChart :fusion="detail.data" :regions="scene?.regions ?? []" :cameras="cameras" />
    </section>
    <section class="columns">
      <div class="panel">
        <h2>区域统计</h2>
        <div class="table-wrap"><table>
          <thead><tr><th>区域</th><th>人数</th><th>面积 (m²)</th><th>平均密度 (人/m²)</th></tr></thead>
          <tbody>
            <tr v-for="region in detail.data.region_stats" :key="region.region_id">
              <td>{{ region.name || region.region_id }}</td><td>{{ region.person_count }}</td><td>{{ region.area_m2.toFixed(2) }}</td><td>{{ region.mean_density_person_per_m2.toFixed(3) }}</td>
            </tr>
            <tr v-if="!detail.data.region_stats.length"><td colspan="4" class="muted">该融合结果没有区域统计</td></tr>
          </tbody>
        </table></div>
      </div>
      <div class="panel">
        <h2>融合说明</h2>
        <p>覆盖单元格：{{ detail.data.coverage_mask.flat().filter(Boolean).length }}</p>
        <p>融合位置：{{ detail.data.fused_positions.length }}</p>
        <p>无效视角：{{ detail.data.metadata.invalid_camera_ids?.join('、') || '无' }}</p>
        <p v-for="warning in detail.data.metadata.warnings" :key="warning" class="warn">{{ warning }}</p>
      </div>
    </section>
  </template>
</template>
