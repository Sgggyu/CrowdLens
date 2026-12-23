<script setup lang="ts">
import { computed, ref } from 'vue'
import { formatTime, getPath } from '../api'
import { useQuery } from '../query'
import { cameras, sceneId } from '../store'
import type { Calibration, Session } from '../types'
import QueryState from '../components/QueryState.vue'

const selectedId = ref('')
const camera = computed(() => cameras.value.find(item => item.camera_id === selectedId.value))
const calibrations = useQuery<Calibration[]>(() => camera.value ? `/cameras/${encodeURIComponent(camera.value.camera_id)}/calibrations` : '')
const selectedCalibration = computed(() => calibrations.data?.find(item => item.is_active) ?? calibrations.data?.at(-1))
const detail = useQuery<Calibration>(() => selectedCalibration.value ? `/calibrations/${encodeURIComponent(selectedCalibration.value.calibration_id)}` : '')
const sessionDetails = useQuery<Session[]>(() => sceneId.value && getPath('/sessions', { scene_id: sceneId.value }))
</script>

<template>
  <p class="panel info">系统管理逻辑相机视角，不管理 Android 手机等物理设备。设备到相机的绑定由采集端与数据来源负责。</p>
  <section class="panel">
    <h2>场景逻辑相机 · {{ sceneId }}</h2>
    <QueryState :query="{ loading: false, error: '', data: cameras }" :empty="!cameras.length ? '当前场景没有逻辑相机' : ''" />
    <div class="table-wrap"><table>
      <thead><tr><th>camera_id</th><th>名称</th><th>状态</th><th>安装位置 (m)</th><th>姿态 (°)</th><th>FOV</th><th>地面可见区域</th><th>当前有效标定</th><th>详情</th></tr></thead>
      <tbody><tr v-for="item in cameras" :key="item.camera_id" :class="{ selected: selectedId === item.camera_id }">
        <td>{{ item.camera_id }}</td><td>{{ item.name }}</td><td>{{ item.enabled ? '已启用' : '已停用' }}</td>
        <td>{{ item.install_position?.join(', ') ?? '未配置' }}</td>
        <td>{{ item.pose ? `偏航 ${item.pose.yaw_deg ?? '—'} / 俯仰 ${item.pose.pitch_deg ?? '—'} / 翻滚 ${item.pose.roll_deg ?? '—'}` : '未配置' }}</td>
        <td>{{ item.fov_deg == null ? '未配置' : `${item.fov_deg}°` }}</td>
        <td>{{ item.visible_polygon ? `${item.visible_polygon.length} 个顶点` : '未配置' }}</td>
        <td>{{ item.active_calibration_id || '未标定' }}</td>
        <td><button class="link" @click="selectedId = selectedId === item.camera_id ? '' : item.camera_id">{{ selectedId === item.camera_id ? '收起' : '查看标定' }}</button></td>
      </tr></tbody>
    </table></div>
  </section>
  <section v-if="camera" class="columns">
    <div class="panel"><h2>标定版本 · {{ camera.camera_id }}</h2><QueryState :query="calibrations" :empty="!calibrations.data?.length ? '该逻辑相机没有标定版本' : ''" />
      <div class="table-wrap"><table><thead><tr><th>版本</th><th>有效</th><th>尺寸</th><th>坐标单位</th><th>来源</th></tr></thead>
        <tbody><tr v-for="item in calibrations.data" :key="item.calibration_id"><td>{{ item.calibration_id }} · V{{ item.version }}</td><td>{{ item.is_active ? '是' : '否' }}</td><td>{{ item.image_width }}×{{ item.image_height }}</td><td>{{ item.coordinate_unit }}</td><td>{{ item.source }}<br />{{ item.source_file }}</td></tr></tbody></table></div>
    </div>
    <div class="panel"><h2>当前标定详情</h2><QueryState :query="detail" :empty="!selectedCalibration ? '相机尚无可用标定' : ''" />
      <template v-if="detail.data"><p><strong>{{ detail.data.calibration_id }}</strong> · V{{ detail.data.version }} · {{ detail.data.image_width }}×{{ detail.data.image_height }} px</p>
        <p>世界坐标：{{ detail.data.world_coordinate_note }}</p><p>畸变处理：{{ detail.data.distortion_note }}</p>
        <p>预处理：{{ detail.data.preprocessing_note }}</p><p>创建时间：{{ formatTime(detail.data.created_at) }}</p></template>
    </div>
  </section>
  <section class="panel">
    <h2>采集会话与预期视角</h2>
    <QueryState :query="sessionDetails" :empty="!sessionDetails.data?.length ? '当前场景尚无采集会话' : ''" />
    <div class="table-wrap"><table><thead><tr><th>session_id</th><th>名称</th><th>数据来源</th><th>状态</th><th>创建时间</th><th>预期逻辑视角</th></tr></thead>
      <tbody><tr v-for="item in sessionDetails.data" :key="item.session_id"><td>{{ item.session_id }}</td><td>{{ item.name }}</td><td>{{ item.source }}</td><td>{{ item.status }}</td><td>{{ formatTime(item.created_at) }}</td><td>{{ item.expected_camera_ids.join('、') || '未配置' }}</td></tr></tbody></table></div>
  </section>
</template>

<style scoped>
.info { background: #eaf7f4; color: #194e48; }
</style>
