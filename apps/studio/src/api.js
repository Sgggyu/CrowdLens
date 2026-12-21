// 调用后端接口并解析统一错误信息
async function requestJson(path, options = {}) {
  const response = await fetch(path, options)
  const contentType = response.headers.get('content-type') || ''
  const payload = contentType.includes('application/json') ? await response.json() : null
  if (!response.ok) {
    const message = payload?.detail || `请求失败 (${response.status})`
    const error = new Error(typeof message === 'string' ? message : JSON.stringify(message))
    error.status = response.status
    error.code = payload?.code
    throw error
  }
  return payload
}

// 查询最近图片列表
export function fetchCaptures(pageSize = 30) {
  return requestJson(`/api/v1/captures?page=1&page_size=${pageSize}`)
}

// 查询单张图片详情
export function fetchCapture(captureId) {
  return requestJson(`/api/v1/captures/${encodeURIComponent(captureId)}`)
}

// 查询单张图片检测结果
export function fetchCaptureDetections(captureId) {
  return requestJson(`/api/v1/captures/${encodeURIComponent(captureId)}/detections`)
}

// 触发单图检测
export function triggerCaptureDetection(captureId) {
  return requestJson(`/api/v1/captures/${encodeURIComponent(captureId)}/detections`, {
    method: 'POST',
  })
}

// 查询检测结果列表
export function fetchDetections(pageSize = 50) {
  return requestJson(`/api/v1/detections?page=1&page_size=${pageSize}`)
}

// 查询最近同步批次（根据会话）
export function fetchSessionBatches(sessionId) {
  return requestJson(`/api/v1/sessions/${encodeURIComponent(sessionId)}/batches`)
}

// 查询图片原图二进制内容并返回可展示地址
export async function fetchCaptureImageBlob(captureId) {
  const response = await fetch(`/api/v1/captures/${encodeURIComponent(captureId)}/image`)
  if (!response.ok) {
    throw new Error(`图片读取失败 (${response.status})`)
  }
  return URL.createObjectURL(await response.blob())
}

// 健康检查
export function fetchHealth() {
  return requestJson('/api/v1/health')
}
