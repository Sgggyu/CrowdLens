<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { sendJson } from '../api'
import { useAction } from '../query'
import { cameras, scene, selectScene, useCatalog } from '../store'
import type { Scene } from '../types'
import QueryState from '../components/QueryState.vue'
import SceneEditor from '../components/SceneEditor.vue'
import CameraEditor from '../components/CameraEditor.vue'
import CalibrationPanel from '../components/CalibrationPanel.vue'

const catalog = useCatalog()
const selectedCameraId = ref('')
const camera = computed(() => cameras.value.find(item => item.camera_id === selectedCameraId.value) ?? cameras.value[0])
watch(cameras, list => {
  if (!selectedCameraId.value || !list.some(item => item.camera_id === selectedCameraId.value)) {
    selectedCameraId.value = list[0]?.camera_id ?? ''
  }
}, { immediate: true })
const showCreate = ref(false)
const createModel = reactive({
  scene_id: '', name: '', description: '', world_origin_x_m: 0, world_origin_y_m: 0,
  width_m: 10, height_m: 10, alarm_threshold: null as number | null, grid_resolution_m: 0.5,
  regions: '[]',
})
const create = useAction()
const sceneOptions = computed(() => catalog.scenes.data ?? [])

// 创建完整场景，并可选择将它设为当前工作空间。
function createScene() {
  create.submitAction(async () => {
    if (!createModel.scene_id.trim() || !createModel.name.trim() || createModel.width_m <= 0 || createModel.height_m <= 0 || createModel.grid_resolution_m <= 0) throw new Error('请填写场景 ID、名称和大于零的尺寸、网格分辨率')
    let regions: Scene['regions']
    try { regions = JSON.parse(createModel.regions) } catch { throw new Error('区域列表必须是有效 JSON') }
    if (!Array.isArray(regions) || regions.some(region => !region.region_id || !Array.isArray(region.polygon) || region.polygon.length < 3)) throw new Error('区域格式应为 [{region_id,name,polygon:[[x,y],...]}]')
    const value = await sendJson<Scene>('/scenes', 'POST', {
      scene_id: createModel.scene_id.trim(), name: createModel.name.trim(), description: createModel.description || null,
      world_origin_x_m: createModel.world_origin_x_m, world_origin_y_m: createModel.world_origin_y_m,
      width_m: createModel.width_m, height_m: createModel.height_m,
      alarm_threshold: createModel.alarm_threshold, grid_resolution_m: createModel.grid_resolution_m, regions,
    })
    selectScene(value)
    showCreate.value = false
    return `场景 ${value.name} 已创建并选为当前场景`
  })
}
</script>

<template>
  <div class="columns">
    <section class="panel">
      <div class="row"><h2>场景配置</h2><button class="secondary" @click="showCreate = !showCreate">{{ showCreate ? '收起新建' : '新建场景' }}</button></div>
      <QueryState :query="catalog.scenes" :empty="!sceneOptions.length ? '暂无场景，请创建一个场景' : ''" />
      <label v-if="sceneOptions.length">编辑场景
        <select :value="scene?.scene_id" @change="selectScene(sceneOptions.find(item => item.scene_id === ($event.target as HTMLSelectElement).value))">
          <option v-for="item in sceneOptions" :key="item.scene_id" :value="item.scene_id">{{ item.name }} · {{ item.scene_id }}</option>
        </select>
      </label>
      <form v-if="showCreate" class="panel create-form" @submit.prevent="createScene">
        <h3>创建场景</h3>
        <div class="fields">
          <label>场景 ID<input v-model="createModel.scene_id" required pattern="[A-Za-z0-9][A-Za-z0-9_.-]{0,63}" placeholder="SCENE_001" /></label>
          <label>名称<input v-model="createModel.name" required /></label>
          <label class="full">说明<textarea v-model="createModel.description" /></label>
          <label>原点 X (m)<input v-model.number="createModel.world_origin_x_m" type="number" step="any" /></label>
          <label>原点 Y (m)<input v-model.number="createModel.world_origin_y_m" type="number" step="any" /></label>
          <label>宽度 (m)<input v-model.number="createModel.width_m" type="number" min="0.01" step="any" required /></label>
          <label>高度 (m)<input v-model.number="createModel.height_m" type="number" min="0.01" step="any" required /></label>
          <label>人数阈值<input v-model.number="createModel.alarm_threshold" type="number" min="0" /></label>
          <label>网格边长 (m)<input v-model.number="createModel.grid_resolution_m" type="number" min="0.01" max="10" step="any" required /></label>
          <label class="full">区域列表 JSON<textarea v-model="createModel.regions" /></label>
        </div>
        <p v-if="create.error" class="error">{{ create.error }}</p><p v-if="create.message" class="success">{{ create.message }}</p>
        <button >{{ create.busy ? '创建中…' : '创建场景' }}</button>
      </form>
    </section>
    <section v-if="scene" class="panel"><h2>编辑场景参数</h2><SceneEditor :key="scene.scene_id" :scene="scene" /></section>
  </div>
  <section class="panel">
    <div class="row">
      <div><h2>逻辑相机与标定</h2><p class="muted">这里只管理逻辑视角。物理采集设备由采集端管理。</p></div>
      <label>相机选择
        <select v-model="selectedCameraId" :disabled="!cameras.length"><option v-if="!cameras.length" value="">暂无相机</option>
          <option v-for="item in cameras" :key="item.camera_id" :value="item.camera_id">{{ item.camera_id }} · {{ item.name }}</option>
        </select>
      </label>
    </div>
    <QueryState :query="catalog.cameraList" :empty="!cameras.length ? '该场景暂无逻辑相机' : ''" />
  </section>
  <div v-if="camera" class="columns">
    <section class="panel"><h2>相机配置 · {{ camera.camera_id }}</h2><CameraEditor :key="camera.camera_id" :camera="camera" /></section>
    <section class="panel"><h2>标定版本 · {{ camera.camera_id }}</h2><CalibrationPanel :key="camera.camera_id" :camera="camera" /></section>
  </div>
</template>

<style scoped>
.create-form { background: #f8fafb; box-shadow: none; }
</style>
