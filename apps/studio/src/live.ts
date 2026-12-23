import { onMounted, onUnmounted, ref } from 'vue'
import { refreshPage } from './query'

// 订阅服务端事件并在断线期间定时同步页面。
export function useLiveUpdates() {
  const status = ref('正在连接')
  let stream: EventSource | undefined
  let timer: number | undefined
  let polling: number | undefined

  // 合并同一批次短时间内连续到达的事件。
  function scheduleRefresh() {
    window.clearTimeout(timer)
    timer = window.setTimeout(refreshPage, 350)
  }

  // 断线期间保留浏览器自动重连，并避免重复创建轮询。
  function startPolling() {
    status.value = '轮询中 · 4 秒'
    polling ??= window.setInterval(refreshPage, 4000)
  }

  // 页面退出时关闭连接与所有等待中的刷新。
  function stopUpdates() {
    stream?.close()
    stream = undefined
    window.clearTimeout(timer)
    window.clearInterval(polling)
    polling = undefined
  }

  // 从浏览器的前进后退缓存恢复时重新连接。
  function startUpdates() {
    if (stream) return
    if (!window.EventSource) return startPolling()
    stream = new EventSource('/api/v1/events/stream')
    for (const event of ['capture_received', 'fusion_created', 'alarm_created']) {
      stream.addEventListener(event, scheduleRefresh)
    }
    stream.onerror = startPolling
    stream.onopen = () => {
      if (polling !== undefined) refreshPage()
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
