<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { formatTime, getPath, sendJson } from '../api'
import { refreshPage, useAction, useQuery } from '../query'
import { sceneId } from '../store'
import type { Alarms, Scene } from '../types'
import QueryState from '../components/QueryState.vue'

const status = ref('')
const page = ref(1)
const alarmList = useQuery<Alarms>(() => getPath('/alarms', {
  scene_id: sceneId.value, status: status.value, page: page.value, page_size: 20,
}))
const thresholdInput = ref('')
const thresholdScene = useQuery<Scene>(() => sceneId.value ? `/scenes/${encodeURIComponent(sceneId.value)}` : '')
const thresholdBusy = ref(false)
const thresholdError = ref('')
const thresholdMessage = ref('')
const acknowledgeNote = ref('')
const acknowledgeState = useAction()
const acknowledge = reactive(acknowledgeState)
watch(() => thresholdScene.data?.alarm_threshold, value => { thresholdInput.value = value == null ? '' : String(value) }, { immediate: true })
const maxPage = computed(() => Math.max(1, Math.ceil((alarmList.data?.total ?? 0) / 20)))

// 修改单一场景告警阈值并刷新场景目录。
async function saveThreshold() {
  if (thresholdBusy.value) return
  thresholdBusy.value = true
  thresholdError.value = ''
  thresholdMessage.value = ''
  try {
    const threshold = thresholdInput.value.trim() === '' ? null : Number(thresholdInput.value)
    if (threshold !== null && (!Number.isInteger(threshold) || threshold < 0)) throw new Error('人数阈值必须是非负整数')
    await sendJson<Scene>(`/scenes/${encodeURIComponent(sceneId.value)}`, 'PATCH', { alarm_threshold: threshold })
    thresholdMessage.value = '场景告警阈值已保存'
    refreshPage()
  } catch (error) {
    thresholdError.value = error instanceof Error ? error.message : String(error)
  } finally {
    thresholdBusy.value = false
  }
}

// 提交告警确认说明并更新当前页。
function acknowledgeAlarm(alarmId: string) {
  acknowledgeState.submitAction(async () => {
    await sendJson(`/alarms/${encodeURIComponent(alarmId)}/acknowledge`, 'POST', { note: acknowledgeNote.value.trim() || null })
    return `告警 ${alarmId} 已确认`
  })
}
</script>

<template>
  <section class="panel">
    <div class="row"><div><h2>场景告警阈值</h2><p class="muted">告警按场景人数阈值触发。留空表示不启用阈值。</p></div>
      <form class="toolbar" @submit.prevent="saveThreshold">
        <label>阈值 (人)<input v-model="thresholdInput" type="number" min="0" placeholder="不启用" /></label>
        <button :disabled="thresholdBusy">{{ thresholdBusy ? '保存中…' : '保存阈值' }}</button>
      </form>
    </div>
    <p v-if="thresholdError" class="error">{{ thresholdError }}</p><p v-if="thresholdMessage" class="success">{{ thresholdMessage }}</p>
    <QueryState :query="thresholdScene" />
    <p v-if="thresholdScene.data" class="muted">当前场景阈值：{{ thresholdScene.data.alarm_threshold ?? '未启用' }} 人</p>
  </section>
  <section class="panel">
    <div class="row"><h2>告警记录</h2>
      <label>处理状态<select v-model="status" @change="page = 1"><option value="">全部</option><option value="active">待确认</option><option value="acknowledged">已确认</option></select></label>
    </div>
    <div v-if="alarmList.data" class="toolbar">
      <span class="badge danger">待确认 {{ alarmList.data.status_counts.active }}</span>
      <span class="badge ok">已确认 {{ alarmList.data.status_counts.acknowledged }}</span>
      <span class="muted">共 {{ alarmList.data.total }} 条</span>
    </div>
    <QueryState :query="alarmList" :empty="!alarmList.data?.items.length ? '没有符合条件的告警记录' : ''" />
    <p v-if="acknowledge.error" class="error" role="alert">{{ acknowledge.error }}</p>
    <p v-if="acknowledge.message" class="success" role="status">{{ acknowledge.message }}</p>
    <label v-if="alarmList.data?.items.some(alarm => alarm.status === 'active')">确认说明<input v-model="acknowledgeNote" maxlength="500" placeholder="可选 · 说明处理情况" /></label>
    <div class="table-wrap"><table>
      <thead><tr><th>级别</th><th>场景 / 批次</th><th>融合人数 / 阈值</th><th>告警消息</th><th>产生时间</th><th>状态</th><th>确认时间 / 说明</th><th>操作</th></tr></thead>
      <tbody>
        <tr v-for="alarm in alarmList.data?.items" :key="alarm.alarm_id">
          <td><span class="badge" :class="alarm.level === 'critical' ? 'danger' : 'warn'">{{ alarm.level === 'critical' ? '严重' : '警告' }}</span></td>
          <td>{{ alarm.scene_id }}<br />{{ alarm.session_id }} / {{ alarm.batch_id }}</td>
          <td>{{ alarm.person_count }} / {{ alarm.threshold }}</td><td class="wrap">{{ alarm.message }}</td>
          <td>{{ formatTime(alarm.created_at) }}</td><td>{{ alarm.status === 'active' ? '待确认' : '已确认' }}</td>
          <td class="wrap">{{ formatTime(alarm.acknowledged_at) }}<br />{{ alarm.acknowledge_note || '—' }}</td>
          <td><button v-if="alarm.status === 'active'" class="secondary" :disabled="acknowledge.busy" @click="acknowledgeAlarm(alarm.alarm_id)">确认</button><span v-else class="muted">已完成</span></td>
        </tr>
      </tbody>
    </table></div>
    <div v-if="alarmList.data && alarmList.data.total" class="row pager">
      <button class="secondary" :disabled="page <= 1" @click="page--">上一页</button>
      <span>第 {{ page }} / {{ maxPage }} 页</span>
      <button class="secondary" :disabled="page >= maxPage" @click="page++">下一页</button>
    </div>
  </section>
</template>

<style scoped>
.pager { justify-content: flex-end; }
</style>
