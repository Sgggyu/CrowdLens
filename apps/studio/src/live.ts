import { onMounted, onUnmounted, ref } from 'vue'
import { refreshPage, type RefreshScope } from './query'

// 订阅服务端事件并在断线期间定时同步页面。
export function useLiveUpdates() {
  const status = ref('正在连接')
  let stream: EventSource | undefined
  let timer: number | undefined
  let polling: number | undefined
  const pendingScopes = new Set<RefreshScope>()

  // 合并同一批次短时间内到达的事件，只刷新事件对应的业务范围。
  function scheduleRefresh(scope: RefreshScope) {
    pendingScopes.add(scope)
    window.clearTimeout(timer)
    timer = window.setTimeout(() => {
      const scopes = [...pendingScopes]
      pendingScopes.clear()
      for (const item of scopes) refreshPage(item)
    }, 350)
  }

  // 模拟一次完整同步，覆盖断线期间可能缺失的各类事件。
  function refreshLiveScopes() {
    for (const scope of ['capture', 'fusion', 'alarm'] as const) refreshPage(scope)
  }

  // 断线期间保留浏览器自动重连，并避免重复创建轮询。
  function startPolling() {
    status.value = '轮询中 · 4 秒'
    polling ??= window.setInterval(refreshLiveScopes, 4000)
  }

  // 页面退出时关闭连接与所有等待中的刷新。
  function stopUpdates() {
    stream?.close()
    stream = undefined
    window.clearTimeout(timer)
    window.clearInterval(polling)
    pendingScopes.clear()
    polling = undefined
  }

  // 从浏览器的前进后退缓存恢复时重新连接。
  function startUpdates() {
    if (stream) return
    if (!window.EventSource) return startPolling()
    stream = new EventSource('/api/v1/events/stream')
    stream.addEventListener('capture_received', () => scheduleRefresh('capture'))
    stream.addEventListener('fusion_created', () => scheduleRefresh('fusion'))
    stream.addEventListener('alarm_created', () => scheduleRefresh('alarm'))
    stream.onerror = startPolling
    stream.onopen = () => {
      if (polling !== undefined) refreshLiveScopes()
      window.clearInterval(polling)
      polling = undefined
      status.value = '实时连接'
    }
  }

  onMounted(() => {
    startUpdates()
    window.addEventListener('pagehide', stopUpdates)
    window.addEventListener('pageshow', startUpdates)
  })
  onUnmounted(() => {
    stopUpdates()
    window.removeEventListener('pagehide', stopUpdates)
    window.removeEventListener('pageshow', startUpdates)
  })
  return status
}
