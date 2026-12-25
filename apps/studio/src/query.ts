import { onScopeDispose, ref, shallowReactive, watch } from 'vue'
import { getErrorMessage, getJson } from './api'

export type RefreshScope = 'capture' | 'fusion' | 'alarm'
export const refreshIds = shallowReactive<Record<'all' | RefreshScope, number>>({ all: 0, capture: 0, fusion: 0, alarm: 0 })

// 按业务范围通知查询重新读取数据，不传范围表示全局刷新。
export function refreshPage(scope?: RefreshScope) {
  refreshIds[scope ?? 'all']++
}

// 跟随查询地址和指定刷新范围读取数据，空地址表示尚未选择资源。
export function useQuery<T>(
  getKey: () => string,
  load: (key: string, signal: AbortSignal) => Promise<T> = getJson,
  scopes: RefreshScope[] = ['capture', 'fusion', 'alarm'],
) {
  const state = shallowReactive<{ data?: T; loading: boolean; error: string }>({ loading: false, error: '' })
  let controller: AbortController | undefined
  let queued = false

  // 同一查询只保留一个待执行的刷新，避免慢请求被实时事件反复取消。
  async function loadQuery() {
    const key = getKey()
    if (!key) return
    if (state.loading) {
      queued = true
      return
    }

    // 切换资源或离开页面后，原请求不得回写界面。
    controller = new AbortController()
    const signal = controller.signal
    state.loading = true
    try {
      const data = await load(key, signal)
      if (signal.aborted) return
      state.data = data
      state.error = ''
    } catch (error) {
      if (!signal.aborted) state.error = getErrorMessage(error)
    } finally {
      if (!signal.aborted) {
        state.loading = false
        if (queued) {
          queued = false
          void loadQuery()
        }
      }
    }
  }

  // 清除前一个筛选范围的内容，后台刷新时保留当前内容。
  watch(getKey, () => {
    controller?.abort()
    queued = false
    state.data = undefined
    state.loading = false
    state.error = ''
    void loadQuery()
  }, { immediate: true })
  watch(() => [refreshIds.all, ...scopes.map(scope => refreshIds[scope])], loadQuery)
  onScopeDispose(() => controller?.abort())
  return state
}

// 管理提交期间的按钮状态与操作反馈。
export function useAction() {
  const busy = ref(false)
  const error = ref('')
  const message = ref('')

  // 阻止重复提交，并在成功后同步关联数据。
  async function submitAction(action: () => Promise<string>) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    message.value = ''
    try {
      message.value = await action()
      refreshPage()
    } catch (reason) {
      error.value = getErrorMessage(reason)
    } finally {
      busy.value = false
    }
  }
  return { busy, error, message, submitAction }
}
