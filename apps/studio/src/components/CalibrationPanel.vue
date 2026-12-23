<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { sendJson } from '../api'
import { refreshPage, useAction, useQuery } from '../query'
import type { Calibration, Camera, CalibrationNotes } from '../types'
import QueryState from './QueryState.vue'

const props = defineProps<{ camera: Camera }>()
const list = useQuery<Calibration[]>(() => `/cameras/${encodeURIComponent(props.camera.camera_id)}/calibrations` as string)
const chosenId = ref('')
const selected = computed(() => list.data?.find(item => item.calibration_id === chosenId.value) ?? list.data?.find(item => item.is_active) ?? list.data?.at(-1))
const detail = useQuery<Calibration>(() => selected.value ? `/calibrations/${encodeURIComponent(selected.value.calibration_id)}` : '')
const showCreate = ref(false)
const mode = ref<'points' | 'matrix'>('points')
const points = ref(Array.from({ length: 4 }, () => ({ image: '', world: '' })))
const homography = ref<number[][]>()
const model = reactive({
  calibration_id: '', version: '', image_width: 1920, image_height: 1080,
  intrinsic_matrix: '[[1,0,0],[0,1,0],[0,0,1]]', distortion_coeffs: '[0,0,0,0,0]',
  rotation_matrix: '[[1,0,0],[0,1,0],[0,0,1]]', translation_vector: '[0,0,0]', homography_matrix: '',
  coordinate_unit: 'm', source: '四点人工标定', source_file: '人工输入',
  world_coordinate_note: '统一地面坐标系，单位为米', distortion_note: '畸变系数按标定值填写',
  preprocessing_note: '使用原始采集图像分辨率', is_active: false,
})
const solveState = useAction()
const createState = useAction()
const activateState = useAction()
const updateState = useAction()
const solve = reactive(solveState)
const create = reactive(createState)
const activate = reactive(activateState)
const update = reactive(updateState)
const editNotes = ref(false)
const notes = ref<CalibrationNotes>({ source: '', source_file: '', world_coordinate_note: '', distortion_note: '', preprocessing_note: '' })

// 切换相机后清除旧版本选择，列表刷新后优先展示当前有效版本。
watch(() => props.camera.camera_id, () => {
  chosenId.value = ''
  homography.value = undefined
  showCreate.value = false
  model.calibration_id = `CAL_${props.camera.camera_id}_V${(list.data?.length ?? 0) + 1}`
}, { immediate: true })
watch(() => list.data, items => {
  if (chosenId.value && !items?.some(item => item.calibration_id === chosenId.value)) chosenId.value = ''
  if (!chosenId.value) model.calibration_id = `CAL_${props.camera.camera_id}_V${(items?.length ?? 0) + 1}`
})
watch(() => detail.data, item => {
  if (item) notes.value = {
    source: item.source, source_file: item.source_file, world_coordinate_note: item.world_coordinate_note,
    distortion_note: item.distortion_note, preprocessing_note: item.preprocessing_note,
  }
}, { immediate: true })
watch(() => mode.value, () => { homography.value = undefined })

function parseMatrix(text: string, label: string): number[][] | number[] {
  try {
    const value = JSON.parse(text)
    if (!Array.isArray(value)) throw new Error()
    return value
  } catch { throw new Error(`${label} 必须是有效 JSON 数组`) }
}
function solvePoints() {
  solveState.submitAction(async () => {
    const image_points = points.value.map((item, index) => {
      const point = parseMatrix(`[${item.image}]`, `第 ${index + 1} 组图像点`) as number[]
      if (point.length !== 2 || point.some(value => !Number.isFinite(value))) throw new Error(`第 ${index + 1} 组图像点需填写两个有限数值 u,v`)
      return point
    })
    const world_points = points.value.map((item, index) => {
      const point = parseMatrix(`[${item.world}]`, `第 ${index + 1} 组地面点`) as number[]
      if (point.length !== 2 || point.some(value => !Number.isFinite(value))) throw new Error(`第 ${index + 1} 组地面点需填写两个有限数值 x,y`) 
      return point
    })
    const result = await sendJson<{ homography_matrix: number[][] }>('/calibrations/solve-homography', 'POST', { image_points, world_points })
    homography.value = result.homography_matrix
    model.homography_matrix = JSON.stringify(result.homography_matrix)
    return '单应矩阵求解完成'
  })
}
function createCalibration() {
  createState.submitAction(async () => {
    const required = [model.calibration_id, model.source, model.source_file, model.coordinate_unit, model.world_coordinate_note, model.distortion_note, model.preprocessing_note]
    if (required.some(value => !value.trim()) || !Number.isInteger(model.image_width) || !Number.isInteger(model.image_height) || model.image_width <= 0 || model.image_height <= 0) throw new Error('标定 ID、正整数图像尺寸和所有说明字段均为必填')
    if (model.version && (!Number.isInteger(Number(model.version)) || Number(model.version) < 1)) throw new Error('版本号必须是正整数')
    if (mode.value === 'points' && !homography.value) throw new Error('请先成功求解四点单应矩阵')
    const intrinsic_matrix = parseMatrix(model.intrinsic_matrix, 'intrinsic_matrix')
    const distortion_coeffs = parseMatrix(model.distortion_coeffs, 'distortion_coeffs')
    const rotation_matrix = parseMatrix(model.rotation_matrix, 'rotation_matrix')
    const translation_vector = parseMatrix(model.translation_vector, 'translation_vector')
    const homography_matrix = model.homography_matrix.trim() ? parseMatrix(model.homography_matrix, 'homography_matrix') : null
    const payload = {
      calibration_id: model.calibration_id, version: model.version ? Number(model.version) : undefined,
      image_width: model.image_width, image_height: model.image_height,
      intrinsic_matrix, distortion_coeffs, rotation_matrix, translation_vector, homography_matrix,
      coordinate_unit: model.coordinate_unit, source: model.source, source_file: model.source_file,
      world_coordinate_note: model.world_coordinate_note, distortion_note: model.distortion_note,
      preprocessing_note: model.preprocessing_note, is_active: model.is_active,
    }
    await sendJson(`/cameras/${encodeURIComponent(props.camera.camera_id)}/calibrations`, 'POST', payload)
    showCreate.value = false
    refreshPage()
    return '新标定版本已创建'
  })
}
function activateCalibration() {
  activateState.submitAction(async () => {
    if (!selected.value) throw new Error('请先选择标定版本')
    await sendJson(`/calibrations/${encodeURIComponent(selected.value.calibration_id)}/activate`, 'POST')
    return '标定版本已激活'
  })
}
function saveNotes() {
  updateState.submitAction(async () => {
    if (!Object.values(notes.value).every(value => value.trim())) throw new Error('请完整填写标定说明')
    await sendJson(`/calibrations/${encodeURIComponent(selected.value!.calibration_id)}`, 'PATCH', notes.value)
    editNotes.value = false
    return '标定说明已更新，几何参数保持不变'
  })
}
const activeNotes = computed(() => detail.data && notes.value)
</script>

<template>
  <section class="stack">
    <div class="row">
      <label>标定版本
        <select v-model="chosenId" :disabled="!list.data?.length"><option value="">当前有效版本</option>
          <option v-for="item in list.data" :key="item.calibration_id" :value="item.calibration_id">V{{ item.version }} · {{ item.calibration_id }}{{ item.is_active ? ' · 有效' : '' }}</option>
        </select>
      </label>
      <button class="secondary" @click="showCreate = !showCreate">{{ showCreate ? '关闭新建' : '新建标定' }}</button>
    </div>
    <QueryState :query="list" :empty="!list.data?.length ? '该相机尚无标定版本' : ''" />
    <QueryState :query="detail" />
    <template v-if="detail.data && activeNotes">
      <div class="toolbar">
        <span class="badge" :class="detail.data.is_active ? 'ok' : ''">{{ detail.data.is_active ? '当前有效' : '历史版本' }}</span>
        <span>图像 {{ detail.data.image_width }} × {{ detail.data.image_height }}</span><span>单位 {{ detail.data.coordinate_unit }}</span>
        <button v-if="!detail.data.is_active" class="secondary" :disabled="activate.busy" @click="activateCalibration">激活此版本</button>
        <button class="secondary" @click="editNotes = !editNotes">{{ editNotes ? '取消编辑' : '编辑说明' }}</button>
      </div>
      <p v-if="activate.error" class="error">{{ activate.error }}</p><p v-if="activate.message" class="success">{{ activate.message }}</p>
      <form v-if="editNotes" class="fields" @submit.prevent="saveNotes">
        <label>来源<input v-model="notes.source" required /></label><label>来源文件<input v-model="notes.source_file" required /></label>
        <label class="full">坐标说明<textarea v-model="notes.world_coordinate_note" required /></label>
        <label>畸变说明<textarea v-model="notes.distortion_note" required /></label><label>预处理说明<textarea v-model="notes.preprocessing_note" required /></label>
        <p class="muted full">几何参数只读。新几何参数请新建标定版本。</p>
        <p v-if="update.error" class="error full">{{ update.error }}</p><p v-if="update.message" class="success full">{{ update.message }}</p>
        <div><button :disabled="update.busy">保存说明</button></div>
      </form>
      <dl v-else class="facts">
        <dt>来源</dt><dd>{{ activeNotes.source }} · {{ activeNotes.source_file }}</dd>
        <dt>坐标说明</dt><dd>{{ activeNotes.world_coordinate_note }}</dd>
        <dt>畸变说明</dt><dd>{{ activeNotes.distortion_note }}</dd>
        <dt>预处理说明</dt><dd>{{ activeNotes.preprocessing_note }}</dd>
        <dt>单应矩阵</dt><dd>{{ detail.data.homography_matrix ? JSON.stringify(detail.data.homography_matrix) : '无' }}</dd>
      </dl>
    </template>

    <form v-if="showCreate" class="panel" @submit.prevent="createCalibration">
      <h3>新建不可变标定版本</h3>
      <div class="toolbar"><button type="button" :class="mode === 'points' ? '' : 'secondary'" @click="mode = 'points'">四点标定</button><button type="button" :class="mode === 'matrix' ? '' : 'secondary'" @click="mode = 'matrix'">完整 K/R/t 导入</button></div>
      <div v-if="mode === 'points'" class="stack point-list">
        <p class="muted">填写至少四组对应点，图像像素 [u,v] 与地面世界坐标 [x,y] 单位为米。只使用照片对应的有效四点标定。</p>
        <div v-for="(point, index) in points" :key="index" class="fields">
          <label>像素点 {{ index + 1 }} · [u,v]<input v-model="point.image" placeholder="640, 480" required /></label>
          <label>地面点 {{ index + 1 }} · [x,y] m<input v-model="point.world" placeholder="2.0, 3.0" required /></label>
        </div>
        <button class="secondary" type="button" @click="points.push({ image: '', world: '' })">增加对应点</button>
        <button type="button" :disabled="solve.busy" @click="solvePoints">{{ solve.busy ? '正在求解…' : '求解单应矩阵' }}</button>
        <p v-if="solve.error" class="error">{{ solve.error }}</p><p v-if="solve.message" class="success">{{ solve.message }}</p>
        <label>求解结果<input :value="homography ? JSON.stringify(homography) : ''" readonly placeholder="求解成功后自动填入" /></label>
      </div>
      <div class="fields">
        <label>标定 ID<input v-model="model.calibration_id" :placeholder="`CAL_${camera.camera_id}_V${(list.data?.length ?? 0) + 1}`" required /></label>
        <label>版本号<input v-model="model.version" type="number" min="1" placeholder="由服务端递增" /></label>
        <label>图像宽度 (px)<input v-model.number="model.image_width" type="number" min="1" required /></label>
        <label>图像高度 (px)<input v-model.number="model.image_height" type="number" min="1" required /></label>
        <template v-if="mode === 'matrix'">
          <label class="full">内参矩阵 K<textarea v-model="model.intrinsic_matrix" required /></label>
          <label>畸变系数<textarea v-model="model.distortion_coeffs" required /></label>
          <label>旋转矩阵 R<textarea v-model="model.rotation_matrix" required /></label>
          <label>平移向量 t<textarea v-model="model.translation_vector" required /></label>
          <label class="full">可选单应矩阵<textarea v-model="model.homography_matrix" placeholder="留空或填写 3×3 JSON 矩阵" /></label>
        </template>
        <label>坐标单位<input v-model="model.coordinate_unit" required /></label>
        <label>标定来源<input v-model="model.source" required /></label><label>来源文件<input v-model="model.source_file" required /></label>
        <label class="full">世界坐标说明<textarea v-model="model.world_coordinate_note" required /></label>
        <label>畸变说明<textarea v-model="model.distortion_note" required /></label><label>预处理说明<textarea v-model="model.preprocessing_note" required /></label>
        <label class="check full"><input v-model="model.is_active" type="checkbox" />创建后激活</label>
      </div>
      <p v-if="create.error" class="error" role="alert">{{ create.error }}</p><p v-if="create.message" class="success" role="status">{{ create.message }}</p>
      <div class="toolbar"><button :disabled="create.busy">{{ create.busy ? '创建中…' : '创建标定版本' }}</button></div>
    </form>
  </section>
</template>

<style scoped>
.point-list { gap: 12px; }
</style>
