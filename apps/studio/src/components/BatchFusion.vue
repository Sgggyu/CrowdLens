<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import { getJson, getPath, sendJson } from '../api'
import { refreshPage, useAction, useQuery } from '../query'
import type { Batch, Fusion, FusionTask, Page } from '../types'
import FusionSummary from './FusionSummary.vue'
import QueryState from './QueryState.vue'

const props = defineProps<{ batch: Batch; path: string }>()
const force = ref(false)
const taskStatus = ref('')
const { busy, message, error, submitAction } = useAction()
const controller = new AbortController()
const results = useQuery<Page<Fusion>>(() => getPath('/fusion/results', {
  session_id: props.batch.session_id, batch_id: props.batch.batch_id, page: 1, page_size: 1,
}))

// 提交本批次的融合并等待任务进入终态。
function startFusion() {
  submitAction(async () => {
    const signal = controller.signal
    const path = getPath(`${props.path}/fusion`, { force: force.value })
    taskStatus.value = '正在提交任务…'
    let task = await sendJson<FusionTask>(path, 'POST', undefined, signal)

    // 切换批次后停止查询原任务，服务端仍可继续计算。
    while (task.status === 'pending' || task.status === 'running') {
      taskStatus.value = task.status === 'pending' ? '等待融合…' : '融合计算中…'
      await new Promise(resolve => window.setTimeout(resolve, 900))
      signal.throwIfAborted()
      task = await getJson<FusionTask>(`/fusion/tasks/${encodeURIComponent(task.task_id)}`, signal)
    }

    // 失败时也同步可能已写入的单图结果。
    if (task.status === 'failed') {
      refreshPage()
      throw new Error(`融合失败（${task.error?.code}）${task.error?.detail ?? '请检查批次与标定'}`)
    }
    return task.result?.reused ? '已复用该批次的融合结果' : '融合完成'
  })
}
onUnmounted(() => controller.abort())
</script>

<template>
  <section class="panel">
    <div class="row">
      <h2>批次融合</h2>
      <div class="toolbar">
        <label class="check"><input v-model="force" type="checkbox" :disabled="busy" />强制重算</label>
        <button :disabled="busy" @click="startFusion">{{ busy ? taskStatus : '触发融合' }}</button>
      </div>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="message" class="success" role="status">{{ message }}</p>
    <QueryState :query="results" :empty="!results.data?.items.length ? '当前批次尚无融合结果' : ''" />
    <FusionSummary v-if="results.data?.items[0]" :fusion="results.data.items[0]" show-link />
  </section>
</template>
