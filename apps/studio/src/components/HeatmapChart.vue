<script setup lang="ts">
import { computed } from 'vue'
import type { EChartsCoreOption } from 'echarts/core'
import type { CallbackDataParams } from 'echarts/types/dist/shared'
import type { CustomSeriesOption, ScatterSeriesOption } from 'echarts/charts'
import type { Camera, Fusion, Region } from '../types'
import Chart from './Chart.vue'

const props = defineProps<{ fusion: Fusion; regions: Region[]; cameras: Camera[] }>()
const density = computed(() => props.fusion.density_grid)
const currentMaximum = computed(() => Math.max(0, ...density.value.values.flat()))
const maximum = computed(() => currentMaximum.value || 1)
const palette = [
  [255, 246, 204],
  [255, 209, 102],
  [255, 159, 28],
  [244, 81, 30],
  [198, 40, 40],
  [127, 0, 0],
]

// 计算从相机沿给定方向到场景边界的射线终点，用于把视角虚线延伸到场景边缘。
function getRayEndpoint(
  x: number, y: number, dx: number, dy: number,
  left: number, right: number, bottom: number, top: number,
): [number, number] {
  let tMin = -Infinity
  let tMax = Infinity
  for (const [origin, direction, minimum, maximum] of [
    [x, dx, left, right],
    [y, dy, bottom, top],
  ]) {
    if (Math.abs(direction) < 1e-9) {
      if (origin < minimum || origin > maximum) return [x + dx * 12, y + dy * 12]
      continue
    }
    const first = (minimum - origin) / direction
    const second = (maximum - origin) / direction
    tMin = Math.max(tMin, Math.min(first, second))
    tMax = Math.min(tMax, Math.max(first, second))
  }
  if (!Number.isFinite(tMax) || tMax <= 0 || tMax < Math.max(tMin, 0)) {
    return [x + dx * 12, y + dy * 12]
  }
  const distance = Math.min(tMax, 60)
  return [x + dx * distance, y + dy * distance]
}

// 按密度占展示上限的比例在暖色带中线性插值。
function getDensityColor(value: number, maxValue: number) {
  const ratio = Math.max(0, Math.min(1, value / Math.max(maxValue, 1e-9)))
  const position = ratio * (palette.length - 1)
  const index = Math.min(palette.length - 2, Math.floor(position))
  const fraction = position - index
  const start = palette[index]
  const end = palette[index + 1]
  const channels = start.map((channel, channelIndex) => Math.round(channel + (end[channelIndex] - channel) * fraction))
  return `rgb(${channels[0]},${channels[1]},${channels[2]})`
}

const option = computed<EChartsCoreOption>(() => {
  const grid = density.value
  const area = {
    left: grid.origin_x_m,
    right: grid.origin_x_m + grid.cols * grid.cell_size_m,
    bottom: grid.origin_y_m,
    top: grid.origin_y_m + grid.rows * grid.cell_size_m,
  }
  // 将原始网格双线性插值到约 0.125 m 的显示网格，避免大块马赛克（不改变存储网格与密度积分）。
  const subdivision = Math.max(1, Math.round(0.125 / grid.cell_size_m))
  const subCellSize = grid.cell_size_m / subdivision
  const sampleDensity = (worldX: number, worldY: number) => {
    const columnPosition = (worldX - grid.origin_x_m) / grid.cell_size_m - 0.5
    const rowPosition = (worldY - grid.origin_y_m) / grid.cell_size_m - 0.5
    const column0 = Math.max(0, Math.min(grid.cols - 1, Math.floor(columnPosition)))
    const row0 = Math.max(0, Math.min(grid.rows - 1, Math.floor(rowPosition)))
    const column1 = Math.min(grid.cols - 1, column0 + 1)
    const row1 = Math.min(grid.rows - 1, row0 + 1)
    const columnFraction = Math.max(0, Math.min(1, columnPosition - Math.floor(columnPosition)))
    const rowFraction = Math.max(0, Math.min(1, rowPosition - Math.floor(rowPosition)))
    const value00 = grid.values[row0]?.[column0] ?? 0
    const value10 = grid.values[row0]?.[column1] ?? 0
    const value01 = grid.values[row1]?.[column0] ?? 0
    const value11 = grid.values[row1]?.[column1] ?? 0
    return value00 * (1 - columnFraction) * (1 - rowFraction)
      + value10 * columnFraction * (1 - rowFraction)
      + value01 * (1 - columnFraction) * rowFraction
      + value11 * columnFraction * rowFraction
  }
  const cells: [number, number, number][] = []
  const displayRows = grid.rows * subdivision
  const displayColumns = grid.cols * subdivision
  for (let row = 0; row < displayRows; row++) {
    for (let column = 0; column < displayColumns; column++) {
      const x = grid.origin_x_m + (column + 0.5) * subCellSize
      const y = grid.origin_y_m + (row + 0.5) * subCellSize
      cells.push([x, y, sampleDensity(x, y)])
    }
  }

  // 横向放置场景长边 Y（36 m），纵向放置 X 且 X 向下增大（等价于标准俯视图顺时针旋转 90°，避免镜像）。
  const toPlot = (x: number, y: number): [number, number] => [y, x]
  const bounds = { left: area.bottom, right: area.top, bottom: area.left, top: area.right }
  for (const camera of props.cameras) {
    const position = camera.install_position
    if (!position || position.length < 2) continue
    const x = position[0]
    const y = position[1]
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue
    if (y >= area.bottom - 3 && y <= area.top + 3) {
      bounds.left = Math.min(bounds.left, y - 0.7)
      bounds.right = Math.max(bounds.right, y + 0.7)
    }
    if (x >= area.left - 3 && x <= area.right + 3) {
      bounds.bottom = Math.min(bounds.bottom, x - 0.7)
      bounds.top = Math.max(bounds.top, x + 0.7)
    }
  }

  // 用逐格矩形绘制密度热力图，保证世界坐标、单元格和色阶完全可控。
  const densitySeries: CustomSeriesOption = {
    type: 'custom', name: '密度', coordinateSystem: 'cartesian2d', z: 1,
    renderItem(params, api) {
      const cell = cells[params.dataIndex]
      if (!cell) return
      const x0 = cell[0] - subCellSize / 2
      const y0 = cell[1] - subCellSize / 2
      const topLeft = api.coord([y0, x0])
      const bottomRight = api.coord([y0 + subCellSize, x0 + subCellSize])
      return {
        type: 'rect',
        shape: {
          x: Math.min(topLeft[0], bottomRight[0]),
          y: Math.min(topLeft[1], bottomRight[1]),
          width: Math.abs(bottomRight[0] - topLeft[0]),
          height: Math.abs(bottomRight[1] - topLeft[1]),
        },
        style: { fill: getDensityColor(cell[2], maximum.value) },
      }
    },
    data: cells.map((_, index) => index),
    tooltip: {
      formatter: (params: CallbackDataParams) => {
        const cell = cells[params.dataIndex]
        if (!cell) return ''
        return `位置 (${cell[0].toFixed(2)}, ${cell[1].toFixed(2)}) m<br/>密度 ${cell[2].toFixed(3)} 人/m²`
      },
    },
  }

  // 区域边线与相机视角用虚线绘制，共享场景世界坐标。
  const overlays: CustomSeriesOption[] = props.regions.map(region => ({
    type: 'custom', name: region.name || region.region_id, coordinateSystem: 'cartesian2d',
    renderItem(_params, api) {
      const points = region.polygon.map(point => api.coord(toPlot(point[0], point[1])))
      return { type: 'polygon', shape: { points }, style: { fill: 'rgba(255,255,255,0.02)', stroke: '#1d3043', lineWidth: 2 } }
    },
    data: [0], z: 6,
  }))
  const cameraMarkers: ScatterSeriesOption[] = []
  for (const camera of props.cameras) {
    const position = camera.install_position
    if (!position || position.length < 2) continue
    const x = position[0]
    const y = position[1]
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue

    // 有朝向与视场角时绘制短虚线视锥；否则回退到可见区域轮廓。
    const yaw = camera.pose?.yaw_deg
    const fov = camera.fov_deg
    if (typeof yaw === 'number' && typeof fov === 'number' && fov > 0) {
      const startAngle = yaw - fov / 2
      const endAngle = yaw + fov / 2
      const wedgePoints: [number, number][] = [toPlot(x, y)]
      for (let step = 0; step <= 10; step++) {
        const angle = (startAngle + (endAngle - startAngle) * step / 10) * Math.PI / 180
        const dx = Math.cos(angle)
        const dy = Math.sin(angle)
        const endpoint = getRayEndpoint(
          x, y, dx, dy,
          area.left, area.right, area.bottom, area.top,
        )
        wedgePoints.push(toPlot(endpoint[0], endpoint[1]))
      }
      overlays.push({
        type: 'custom', name: `${camera.camera_id} 视角`, coordinateSystem: 'cartesian2d',
        renderItem(_params, api) {
          return {
            type: 'polygon',
            shape: { points: wedgePoints.map(point => api.coord(point)) },
            style: { fill: 'rgba(15,118,110,0.04)', stroke: '#0f766e', lineWidth: 1.4, lineDash: [3, 3] },
          }
        },
        data: [0], z: 4,
      })
    } else if (camera.visible_polygon?.length) {
      overlays.push({
        type: 'custom', name: `${camera.camera_id} 视角`, coordinateSystem: 'cartesian2d',
        renderItem(_params, api) {
          return {
            type: 'polygon',
            shape: { points: camera.visible_polygon!.map(point => api.coord(toPlot(point[0], point[1]))) },
            style: { fill: 'rgba(15,118,110,0.04)', stroke: '#0f766e', lineWidth: 1.4, lineDash: [3, 3] },
          }
        },
        data: [0], z: 4,
      })
    }

    // 相机安装点使用高对比圆点与标签，便于在热力图上一眼定位。
    cameraMarkers.push({
      type: 'scatter', name: `${camera.camera_id} 相机`, z: 12,
      data: [{ value: toPlot(x, y), name: camera.camera_id }],
      symbol: 'circle', symbolSize: 16,
      itemStyle: { color: '#e11d48', borderColor: '#fff', borderWidth: 2.5 },
      label: {
        show: true, position: 'top', formatter: '{b}', color: '#7f1d1d', fontSize: 11, fontWeight: 700,
        backgroundColor: 'rgba(255,255,255,0.88)', padding: [2, 4], borderRadius: 3,
      },
      tooltip: {
        formatter: () => {
          const parts = [`${camera.camera_id} 安装位置 (${x.toFixed(2)}, ${y.toFixed(2)}) m`]
          if (typeof fov === 'number') parts.push(`FOV ${fov.toFixed(1)}°`)
          if (typeof yaw === 'number') parts.push(`朝向 ${yaw.toFixed(1)}°`)
          return parts.join('<br/>')
        },
      },
    })
  }

  return {
    animation: false,
    tooltip: { trigger: 'item', confine: true },
    grid: { left: 72, right: 38, top: 36, bottom: 48, containLabel: true },
    xAxis: {
      type: 'value', name: 'Y · m', nameLocation: 'middle', nameGap: 30,
      min: bounds.left, max: bounds.right, interval: (bounds.right - bounds.left) / 6,
      axisLabel: { color: '#405269', formatter: (value: number) => value.toFixed(Number.isInteger(value) ? 0 : 1) },
      splitLine: { lineStyle: { color: '#e0e7ed', type: 'dashed' } },
    },
    yAxis: {
      type: 'value', name: 'X · m', inverse: true, min: bounds.bottom, max: bounds.top,
      interval: (bounds.top - bounds.bottom) / 6,
      axisLabel: { color: '#405269', formatter: (value: number) => value.toFixed(Number.isInteger(value) ? 0 : 1) },
      splitLine: { lineStyle: { color: '#e0e7ed', type: 'dashed' } },
    },
    series: [
      densitySeries,
      ...overlays,
      ...cameraMarkers,
    ],
  }
})
</script>

<template>
  <div class="chart-toolbar">
    <div class="legend" aria-label="密度色阶">
      <span>0</span>
      <div class="scale"></div>
      <span>{{ maximum.toFixed(2) }} 人/m²</span>
    </div>
  </div>
  <div class="chart-wrap"><Chart :option="option" label="俯视密度图，坐标单位为米，颜色表示人每平方米" /></div>
</template>

<style scoped>
.chart-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px 24px; }
.legend { display: flex; align-items: center; gap: 8px; color: #34495e; font-size: 12px; }
.scale { width: 210px; height: 12px; border-radius: 3px; border: 1px solid rgba(29,48,67,0.18); background: linear-gradient(90deg, #fff6cc, #ffd166, #ff9f1c, #f4511e, #c62828, #7f0000); }
.chart-wrap { width: 100%; overflow: hidden; }
</style>
