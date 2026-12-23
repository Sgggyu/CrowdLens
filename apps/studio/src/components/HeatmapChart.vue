<script setup lang="ts">
import { computed, ref } from 'vue'
import type { EChartsCoreOption } from 'echarts/core'
import type { CallbackDataParams } from 'echarts/types/dist/shared'
import type { CustomSeriesOption, ScatterSeriesOption } from 'echarts/charts'
import type { Camera, Fusion, Region } from '../types'
import Chart from './Chart.vue'

const props = defineProps<{ fusion: Fusion; regions: Region[]; cameras: Camera[] }>()
const configuredMaximum = ref(0)
const density = computed(() => props.fusion.density_grid)
const currentMaximum = computed(() => Math.max(0, ...density.value.values.flat()))
const maximum = computed(() => configuredMaximum.value > 0 ? configuredMaximum.value : currentMaximum.value || 1)
const option = computed<EChartsCoreOption>(() => {
  const grid = density.value
  const area = {
    left: grid.origin_x_m,
    right: grid.origin_x_m + grid.cols * grid.cell_size_m,
    bottom: grid.origin_y_m,
    top: grid.origin_y_m + grid.rows * grid.cell_size_m,
  }
  const cells: [number, number, number][] = []
  const uncoveredCells: [number, number][] = []
  for (let row = 0; row < grid.rows; row++) {
    for (let column = 0; column < grid.cols; column++) {
      const x = grid.origin_x_m + (column + 0.5) * grid.cell_size_m
      const y = grid.origin_y_m + (row + 0.5) * grid.cell_size_m
      cells.push([x, y, grid.values[row]?.[column] ?? 0])
      if (props.fusion.coverage_mask[row]?.[column] === false) uncoveredCells.push([row, column])
    }
  }

  // 区域边线、相机可见范围与安装位置共享场景米制坐标。
  const overlays: CustomSeriesOption[] = props.regions.map(region => ({
    type: 'custom', name: region.name || region.region_id, coordinateSystem: 'cartesian2d',
    renderItem(_params, api) {
      const points = region.polygon.map(point => api.coord(point))
      return { type: 'polygon', shape: { points }, style: { fill: 'rgba(255,255,255,0.02)', stroke: '#1d3043', lineWidth: 2 } }
    },
    data: [0], z: 6,
  }))
  for (const camera of props.cameras) {
    if (camera.visible_polygon?.length) {
      overlays.push({
        type: 'custom', name: `${camera.camera_id} 可见区域`, coordinateSystem: 'cartesian2d',
        renderItem(_params, api) {
          return { type: 'polygon', shape: { points: camera.visible_polygon!.map(point => api.coord(point)) },
            style: { fill: 'rgba(255,255,255,0)', stroke: '#405c72', lineWidth: 1.5, lineDash: [6, 4] } }
        }, data: [0], z: 4,
      })
    }
  }
  const positions = props.fusion.fused_positions.map(position => [position.x_m, position.y_m, position.confidence])
  const people: ScatterSeriesOption = {
    type: 'scatter', name: '融合人员位置', data: positions,
    symbolSize: 10, itemStyle: { color: '#172738', borderColor: '#fff', borderWidth: 1 }, z: 8,
    tooltip: { formatter: (params: CallbackDataParams) => {
      const position = params.data as number[]
      const match = props.fusion.fused_positions.find(item => item.x_m === position[0] && item.y_m === position[1])
      return `人员位置 (${position[0].toFixed(2)}, ${position[1].toFixed(2)}) m<br/>置信度 ${(position[2] * 100).toFixed(0)}%<br/>来源视角 ${match?.camera_ids.join('、') || '—'}`
    } },
  }
  const coverage: CustomSeriesOption = {
    type: 'custom', name: '未覆盖区域', coordinateSystem: 'cartesian2d',
    renderItem(params, api) {
      const cell = uncoveredCells[params.dataIndex]
      if (!cell) return
      const [row, column] = cell
      const cellSize = grid.cell_size_m
      const x0 = grid.origin_x_m + column * cellSize
      const y0 = grid.origin_y_m + row * cellSize
      const topLeft = api.coord([x0, y0 + cellSize])
      const bottomRight = api.coord([x0 + cellSize, y0])
      return {
        type: 'rect',
        shape: {
          x: topLeft[0],
          y: topLeft[1],
          width: bottomRight[0] - topLeft[0],
          height: bottomRight[1] - topLeft[1],
        },
        style: { fill: 'rgba(45,65,84,0.32)' },
      }
    },
    data: uncoveredCells.map((_, index) => index),
    z: 2,
  }

  // 色阶默认使用当前网格最大值，手动上限会保留并明确显示。
  return {
    animation: false,
    tooltip: { trigger: 'item', confine: true },
    grid: { left: 72, right: 32, top: 30, bottom: 64, containLabel: true },
    xAxis: {
      type: 'value', name: 'X · m', nameLocation: 'middle', nameGap: 30,
      min: area.left, max: area.right, interval: (area.right - area.left) / 6,
      axisLabel: { color: '#405269', formatter: (value: number) => value.toFixed(Number.isInteger(value) ? 0 : 1) },
      splitLine: { lineStyle: { color: '#e0e7ed', type: 'dashed' } },
    },
    yAxis: {
      type: 'value', name: 'Y · m', min: area.bottom, max: area.top, interval: (area.top - area.bottom) / 6,
      axisLabel: { color: '#405269', formatter: (value: number) => value.toFixed(Number.isInteger(value) ? 0 : 1) },
      splitLine: { lineStyle: { color: '#e0e7ed', type: 'dashed' } },
    },
    visualMap: {
      type: 'continuous', min: 0, max: maximum.value, dimension: 2, calculable: true,
      seriesIndex: 0, orient: 'horizontal', left: 'center', bottom: 0,
      text: [`${maximum.value.toFixed(2)} 人/m²`, '0'],
      textStyle: { color: '#34495e' }, inRange: { color: ['#f5fbff', '#b7e3da', '#4ab7a0', '#167a85', '#213d85'] },
    },
    series: [
      { type: 'heatmap', name: '密度', data: cells, z: 1,
        itemStyle: { borderWidth: 0.4, borderColor: 'rgba(255,255,255,0.35)' },
        tooltip: { formatter: (params: CallbackDataParams) => { const point = params.data as number[]; return `位置 (${point[0].toFixed(2)}, ${point[1].toFixed(2)}) m<br/>密度 ${point[2].toFixed(3)} 人/m²` } } },
      coverage,
      ...overlays,
      people,
      ...props.cameras.filter(camera => camera.install_position).map(camera => ({
        type: 'scatter' as const, name: `${camera.camera_id} 安装位置`, z: 7,
        data: [[camera.install_position![0], camera.install_position![1]]],
        symbol: 'triangle', symbolSize: 13, itemStyle: { color: '#263746' },
      })),
    ],
  }
})
</script>

<template>
  <label class="range">展示上限
    <input v-model.number="configuredMaximum" type="number" min="0" step="0.1" placeholder="当前结果最大值" />
    <small>{{ maximum.toFixed(2) }} 人/m²{{ configuredMaximum ? ' · 手动' : ' · 当前最大值' }}</small>
  </label>
  <div class="chart-wrap"><Chart :option="option" label="俯视密度图，坐标单位为米，颜色表示人每平方米" /></div>
</template>

<style scoped>
.range { flex-direction: row; flex-wrap: wrap; align-items: center; }
.range input { width: 175px; }
.chart-wrap { width: 100%; overflow: hidden; }
</style>
