package com.crowdlens.edge.ui.simulation

import com.crowdlens.edge.data.CaptureRepository
import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.EdgeSettings
import com.crowdlens.edge.data.model.SimulatorCapture
import com.crowdlens.edge.ui.SimulationClientState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.isActive
import kotlinx.coroutines.withTimeoutOrNull

// 执行单个模拟客户端的批次拉取、去重与上传循环
class SimulationClientRunner(
    private val repository: CaptureRepository,
    private val clientId: String,
    private val trigger: Channel<Unit>,
    private val readSettings: () -> EdgeSettings,
    private val readClientState: () -> SimulationClientState?,
    private val updateClientState: ((SimulationClientState) -> SimulationClientState) -> Unit,
) {
    // 持续等待通知或轮询并处理新批次
    suspend fun run() {
        var isFirstRun = true
        var lastBatchKey: String? = null
        var pendingUpload: CaptureImage? = null

        while (currentCoroutineContext().isActive) {
            val client = readClientState() ?: break
            if (!client.config.enabled) break
            val settings = readSettings()

            // 等待 MQTT 批次通知或轮询兜底间隔
            val triggerSource: String
            if (isFirstRun) {
                isFirstRun = false
                triggerSource = "启动拉取"
            } else {
                val received = withTimeoutOrNull(settings.simulationPollIntervalMs.coerceAtLeast(300L)) { trigger.receive() }
                triggerSource = if (received != null) "MQTT 批次通知" else "定时轮询"
            }

            // 获取当前批次描述，失败时等待下一轮重试
            val descriptor: SimulatorCapture = try {
                repository.requestSimulatorCapture(settings, client.config.deviceId)
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                updateClientState { it.copy(statusText = "拉取批次失败，等待重试", lastError = error.message ?: "拉取失败") }
                continue
            }
            val batchKey = createBatchKey(descriptor)

            // 同一批次只订阅一次，上传失败时保留待上传项继续重试
            if (batchKey == lastBatchKey) {
                val uploading = pendingUpload
                if (uploading != null && settings.autoUploadSimulation) {
                    pendingUpload = uploadCapture(settings, uploading)
                } else if (uploading == null) {
                    updateClientState { it.copy(statusText = "等待新批次", lastError = null) }
                } else {
                    updateClientState { it.copy(statusText = "等待新批次 · 自动上传已关闭", lastError = null) }
                }
                continue
            }

            // 下载新批次图像并更新订阅缓存队列
            val image = try {
                repository.downloadSimulationCapture(client.config, descriptor, triggerSource)
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                updateClientState { it.copy(statusText = "下载图像失败，等待重试", lastError = error.message ?: "下载失败") }
                continue
            }
            lastBatchKey = batchKey
            updateClientState { clientState ->
                clientState.copy(
                    subscribedHistory = (listOf(image) + clientState.subscribedHistory.filterNot { it.captureId == image.captureId }).take(3),
                    subscribedCount = clientState.subscribedCount + 1,
                    lastTrigger = triggerSource,
                    statusText = if (settings.autoUploadSimulation) "已订阅，正在上传" else "已订阅 · 自动上传已关闭",
                    lastError = null,
                )
            }

            // 按配置自动通过 HTTP 上传当前图像
            pendingUpload = image
            if (settings.autoUploadSimulation) {
                pendingUpload = uploadCapture(settings, image)
            }
        }
    }

    // 上传单个模拟图像，失败时返回待重试图像
    private suspend fun uploadCapture(settings: EdgeSettings, capture: CaptureImage): CaptureImage? {
        return try {
            val uploaded = repository.uploadCapture(settings.receiverUrl, capture)
            updateClientState { state ->
                state.copy(
                    uploadedHistory = (listOf(uploaded) + state.uploadedHistory.filterNot { it.image.captureId == uploaded.image.captureId }).take(3),
                    uploadedCount = state.uploadedCount + 1,
                    statusText = "上传成功 · ${uploaded.serverReceivedAt}",
                    lastError = null,
                )
            }
            null
        } catch (error: CancellationException) {
            throw error
        } catch (error: Exception) {
            updateClientState { it.copy(statusText = "上传失败，等待重试", lastError = error.message ?: "上传失败") }
            capture
        }
    }

    // 生成模拟批次的去重键
    private fun createBatchKey(capture: SimulatorCapture): String {
        val metadata = capture.metadata
        val capturedAt = metadata.optString("captured_at")
        val batchId = metadata.optString("batch_id")
        val sourceFrameId = metadata.optString("source_frame_id")
        return "$batchId|$capturedAt|$sourceFrameId|${capture.imageUrl}"
    }
}
