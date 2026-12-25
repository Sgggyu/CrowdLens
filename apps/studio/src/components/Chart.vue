<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { init, use, type ECharts, type EChartsCoreOption } from 'echarts/core'
import { CustomChart, HeatmapChart as DensityChart, LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

use([CanvasRenderer, LineChart, ScatterChart, CustomChart, DensityChart, GridComponent, LegendComponent, TooltipComponent, VisualMapComponent])
const props = defineProps<{ option: EChartsCoreOption; label: string }>()
const element = ref<HTMLDivElement>()
let chart: ECharts | undefined
let observer: ResizeObserver | undefined

// 侧栏、栅格和屏幕尺寸变化后同步图表尺寸。
onMounted(() => {
  chart = init(element.value!)
  chart.setOption(props.option)
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(element.value!)
})
watch(() => props.option, option => chart?.setOption(option, { notMerge: true }))
onUnmounted(() => {
  observer?.disconnect()
  chart?.dispose()
})

// 将图表画布像素坐标转换为当前网格的数据坐标。
function convertFromPixel(pixel: [number, number]) {
  return chart?.convertFromPixel({ gridIndex: 0 }, pixel)
}
defineExpose({ convertFromPixel })
</script>

<template>
  <div ref="element" role="img" :aria-label="label" class="chart"></div>
</template>

<style scoped>
.chart { height: 350px; min-width: 0; width: 100%; }
</style>
