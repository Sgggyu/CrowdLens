<script setup lang="ts">
import { reactive, watch } from 'vue'
import { sendJson } from '../api'
import { useAction } from '../query'
import type { Camera } from '../types'

const props = defineProps<{ camera: Camera }>()
const model = reactive({ name: '', enabled: true, install: '', pose: '', fov: '', polygon: '' })
const { busy, error, message, submitAction } = useAction()

// 相机属性显示为易读文本，提交时校验并转换 JSON 字段。
watch(() => props.camera.camera_id, () => {
  const camera = props.camera
  model.name = camera.name
  model.enabled = camera.enabled
  model.install = camera.install_position ? JSON.stringify(camera.install_position) : ''
  model.pose = camera.pose ? JSON.stringify(camera.pose) : ''
  model.fov = camera.fov_deg == null ? '' : String(camera.fov_deg)
  model.polygon = camera.visible_polygon ? JSON.stringify(camera.visible_polygon) : ''
}, { immediate: true })

function parseJson(value: string, label: string): unknown {
  if (!value.trim()) return null
  try { return JSON.parse(value) } catch { throw new Error(`${label} JSON 格式无效`) }
}
function saveCamera() {
  submitAction(async () => {
    if (!model.name.trim()) throw new Error('请填写相机名称')
    const install = parseJson(model.install, '安装位置') as number[] | null
    const pose = parseJson(model.pose, '姿态') as Record<string, unknown> | null
    const polygon = parseJson(model.polygon, '可见多边形') as number[][] | null
    if (install && (install.length !== 3 || install.some(value => !Number.isFinite(value)))) throw new Error('安装位置必须是 3 个有限数值 [x,y,z]')
    if (pose && !['yaw_deg', 'pitch_deg', 'roll_deg'].some(key => Number.isFinite(pose[key]))) throw new Error('姿态至少需要填写一个有限角度')
    if (polygon && (polygon.length < 3 || polygon.some(point => point.length !== 2 || point.some(value => !Number.isFinite(value))))) throw new Error('可见区域需要至少 3 组有限数值 [x,y]')
    const fov = model.fov === '' ? null : Number(model.fov)
    if (fov !== null && (!Number.isFinite(fov) || fov <= 0 || fov > 180)) throw new Error('视场角需大于 0 且不超过 180 度')
    await sendJson(`/cameras/${encodeURIComponent(props.camera.camera_id)}`, 'PATCH', {
      name: model.name, enabled: model.enabled, install_position: install, pose, fov_deg: fov, visible_polygon: polygon,
    })
    return '逻辑相机设置已保存'
  })
}
</script>

<template>
  <form class="stack" @submit.prevent="saveCamera">
    <div class="fields">
      <label>相机名称<input v-model="model.name" required /></label>
      <label class="check"><input v-model="model.enabled" type="checkbox" />启用相机</label>
      <label>安装位置 · [x,y,z] m<input v-model="model.install" placeholder="[2, 1, 3] 或留空" /></label>
      <label>姿态 JSON · yaw/pitch/roll (°)<input v-model="model.pose" placeholder='{"yaw_deg": 0}' /></label>
      <label>水平视场角 (°)<input v-model="model.fov" type="number" min="0.01" max="180" step="any" placeholder="未配置" /></label>
      <label class="full">地面可见多边形 · [[x,y], …] m<textarea v-model="model.polygon" placeholder="[[0,0],[5,0],[5,4],[0,4]] 或留空" /></label>
    </div>
    <p>当前有效标定：<strong>{{ camera.active_calibration_id || '未配置' }}</strong></p>
    <p v-if="error" class="error" role="alert">{{ error }}</p><p v-if="message" class="success" role="status">{{ message }}</p>
    <div><button :disabled="busy">{{ busy ? '保存中…' : '保存相机配置' }}</button></div>
  </form>
</template>
