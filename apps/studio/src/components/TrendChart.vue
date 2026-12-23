<script setup lang="ts">
import { computed } from 'vue'
import type { LineSeriesOption } from 'echarts/charts'
import type { TrendItem } from '../types'
import Chart from './Chart.vue'

const props = defineProps<{ items: TrendItem[]; regions?: boolean }>()
const option = computed(() => {
  // 汇总所有批次出现过的视角或区域，缺测位置保留断点。
  const items = props.items
  const series: LineSeriesOption[] = []
  if (props.regions) {
    const names = new Map<string, string>()
    for (const item of items) {
      for (const region of item.region_stats) names.set(region.region_id, region.name)
    }
    for (const [id, name] of names) {
      series.push({
        name: name ? `${name} · ${id}` : id, type: 'line',
        data: items.map(item => item.region_stats.find(region => region.region_id === id)?.person_count ?? null),
      })
    }
  } else {
    series.push({
      name: '融合人数', type: 'line', lineStyle: { width: 3 }, areaStyle: { opacity: 0.06 },
      data: items.map(item => item.fused_person_count),
    })
    const ids = new Set(items.flatMap(item => Object.keys(item.camera_counts)))
    for (const id of ids) {
      series.push({ name: id, type: 'line', data: items.map(item => item.camera_counts[id] ?? null) })
    }
  }

  // 横轴显示批次序号，悬停时用完整的会话和批次区分同名记录。
  return {
    animation: false,
    color: ['#00776a', '#3467d2', '#d67817', '#8152bf', '#c33964', '#227786'],
    tooltip: { trigger: 'axis', confine: true, renderMode: 'richText' },
    legend: { type: 'scroll', left: 0, top: 2, itemGap: 20, textStyle: { color: '#32465a' } },
    grid: { top: 60, left: 42, right: 18, bottom: 33 },
    xAxis: {
      type: 'category', boundaryGap: false,
      data: items.map(item => `${item.session_id} / ${item.batch_id}`),
      axisTick: { show: false }, axisLine: { lineStyle: { color: '#dbe4eb' } },
      axisLabel: { color: '#516479', hideOverlap: true, formatter: (_: string, index: number) => `#${items[index].sequence}` },
    },
    yAxis: {
      type: 'value', minInterval: 1, name: '人', nameGap: 9,
      nameTextStyle: { color: '#516479' }, axisLabel: { color: '#516479' },
      splitLine: { lineStyle: { type: 'dashed', color: '#dae3ea' } },
    },
    series,
  }
})
</script>

<template>
  <Chart v-if="option.series.length && items.length" :option="option" :label="regions ? '区域人数趋势' : '融合人数与单图人数趋势'" />
  <p v-else class="empty">{{ regions ? '所选批次暂无区域统计' : '暂无批次趋势' }}</p>
</template>
