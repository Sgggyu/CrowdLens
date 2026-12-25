// 拼接查询参数，空筛选项不发送给后端。
export function getPath(path: string, params: Record<string, string | number | boolean>) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== '') query.set(key, String(value))
  }
  return `${path}?${query}`
}

// 请求业务接口并统一处理 JSON 与图片的失败响应。
async function requestApi(path: string, options: RequestInit) {
  // 将连接失败与服务端业务错误区分开。
  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, options)
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error(`无法连接服务，请检查网络和 Server。${path}`)
  }
  if (response.ok) return response

  // 兼容业务错误与 FastAPI 的字段校验列表。
  const body = await response.json().catch(() => null)
  let detail = body?.detail
  if (Array.isArray(detail)) {
    detail = detail.map(item => `${item.loc?.join('.') ?? ''} ${item.msg ?? JSON.stringify(item)}`).join('，')
  }
  const reason = typeof detail === 'string' ? detail : JSON.stringify(detail ?? '服务未返回错误详情')
  throw new Error(`请求失败（${response.status} ${body?.code ?? ''}）${reason} · ${body?.path || path}`)
}

// 读取接口的 JSON 响应。
export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await requestApi(path, { signal })
  return response.json()
}

// 提交业务变更，保留无请求体的操作接口。
export async function sendJson<T>(path: string, method: 'POST' | 'PATCH' | 'DELETE', body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await requestApi(path, {
    method, signal,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  return response.json()
}

// 按采集 ID 读取原图。
export async function getImage(captureId: string, signal: AbortSignal) {
  const response = await requestApi(`/captures/${encodeURIComponent(captureId)}/image`, { signal })
  return response.blob()
}

// 提取可在页面显示的失败原因。
export function getErrorMessage(error: unknown) {
  return error instanceof Error ? error.message : String(error)
}

// 按浏览器本地时区展示业务时间。
export function formatTime(value?: string | null) {
  if (!value) return '—'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}
