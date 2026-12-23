<script setup lang="ts">
import { reactive, watch } from 'vue'
import { sendJson } from '../api'
import { useAction } from '../query'
import type { Region, Scene } from '../types'

const props = defineProps<{ scene: Scene }>()
const model = reactive({} as Scene)
const polygonText = reactive<string[]>([])
const { busy, error, message, submitAction } = useAction()

// 每次切换场景时只复制服务端场景字段。
watch(() => props.scene.scene_id, () => {
  Object.assign(model, structuredClone(props.scene))
  polygonText.splice(0, polygonText.length, ...props.scene.regions.map(region => JSON.stringify(region.polygon)))
}, { immediate: true })
function addRegion() {
  model.regions.push({ region_id: `REGION_${model.regions.length + 1}`, name: '', polygon: [[0, 0], [1, 0], [1, 1]] })
  polygonText.push('[[0,0],[1,0],[1,1]]')
}
function removeRegion(index: number) {
  model.regions.splice(index, 1)
  polygonText.splice(index, 1)
}
function saveScene() {
  submitAction(async () => {
    if (!model.name.trim() || model.width_m <= 0 || model.height_m <= 0 || model.grid_resolution_m <= 0) throw new Error('请填写名称和正数场景尺寸、网格分辨率')
    if (model.alarm_threshold != null && model.alarm_threshold < 0) throw new Error('告警阈值不能小于 0')
    // 解析并校验编辑器中的世界坐标点。
    for (let index = 0; index < model.regions.length; index++) {
      let points: unknown
      try {
        points = JSON.parse(polygonText[index] || '')
      } catch {
        throw new Error(`${model.regions[index].region_id} 的顶点 JSON 格式无效`)
      }
      if (!Array.isArray(points) || points.length < 3 || points.some(point => !Array.isArray(point) || point.length !== 2 || point.some(value => typeof value !== 'number' || !Number.isFinite(value)))) {
        throw new Error(`${model.regions[index].region_id} 需要至少 3 组有限数值 [x,y]`)
      }
      model.regions[index].polygon = points as Region['polygon']
    }
    if (model.regions.some(region => !region.region_id.trim())) throw new Error('每个区域都需要区域 ID')
    await sendJson(`/scenes/${encodeURIComponent(model.scene_id)}`, 'PATCH', {
      name: model.name, description: model.description,
      world_origin_x_m: model.world_origin_x_m, world_origin_y_m: model.world_origin_y_m,
      width_m: model.width_m, height_m: model.height_m,
      alarm_threshold: model.alarm_threshold, grid_resolution_m: model.grid_resolution_m,
      regions: model.regions,
    })
    return '场景设置已保存'
  })
}
</script>

<template>
  <form class="stack" @submit.prevent="saveScene">
    <div class="fields">
      <label>场景名称<input v-model="model.name" required maxlength="128" /></label>
      <label>场景 ID<input :value="model.scene_id" disabled /></label>
      <label class="full">场景说明<textarea v-model="model.description" /></label>
      <label>世界原点 X (m)<input v-model.number="model.world_origin_x_m" type="number" step="any" required /></label>
      <label>世界原点 Y (m)<input v-model.number="model.world_origin_y_m" type="number" step="any" required /></label>
      <label>宽度 (m)<input v-model.number="model.width_m" type="number" min="0.01" step="any" required /></label>
      <label>高度 (m)<input v-model.number="model.height_m" type="number" min="0.01" step="any" required /></label>
      <label>告警阈值 (人)<input v-model.number="model.alarm_threshold" type="number" min="0" step="1" placeholder="不启用" /></label>
      <label>网格分辨率 (m)<input v-model.number="model.grid_resolution_m" type="number" min="0.01" max="10" step="any" required /></label>
    </div>
    <div class="row"><h3>区域多边形 · 世界坐标 (m)</h3><button type="button" class="secondary" @click="addRegion">新增区域</button></div>
    <article v-for="(region, index) in model.regions" :key="index" class="panel region">
      <div class="fields">
        <label>区域 ID<input v-model="region.region_id" required /></label>
        <label>名称<input v-model="region.name" /></label>
        <label class="full">顶点 JSON · [[x,y], …]<textarea v-model="polygonText[index]" /></label>
      </div>
      <button type="button" class="secondary" @click="removeRegion(index)">删除区域</button>
    </article>
    <p class="muted">区域顶点以场景世界坐标米保存，至少 3 点。可见区域与场景配置变更不会重算既有融合结果。</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p><p v-if="message" class="success" role="status">{{ message }}</p>
    <div><button :disabled="busy" type="submit">{{ busy ? '保存中…' : '保存场景' }}</button></div>
  </form>
</template>

<style scoped>
.region { padding: 14px; gap: 12px; }
</style>
