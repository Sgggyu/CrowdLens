package com.crowdlens.edge.data.simulation

import com.crowdlens.edge.data.CaptureRepository
import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.CaptureTriggerSource
import com.crowdlens.edge.data.model.EdgeSettings
import com.crowdlens.edge.data.model.SimulationClientConfig
import com.crowdlens.edge.data.model.SimulatorCapture
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.isActive
import kotlinx.coroutines.withTimeoutOrNull

// 执行单个模拟客户端的批次拉取、去重与上传循环
class SimulationClientRunner(
    private val repository: CaptureRepository,
    private val clientConfig: SimulationClientConfig,
    private val settings: EdgeSettings,
    private val trigger: Channel<Unit>,
    private val onEvent: (SimulationClientEvent) -> Unit,
) {
    // 持续等待通知或轮询并处理新批次
    suspend fun run() {
        var isFirstRun = true
        var lastBatchKey: String? = null
        var pendingUpload: CaptureImage? = null

        while (currentCoroutineContext().isActive) {
            // 等待 MQTT 批次通知或轮询兜底间隔
            val triggerSource: CaptureTriggerSource
            if (isFirstRun) {
                isFirstRun = false
                triggerSource = CaptureTriggerSource.STARTUP
            } else {
                val received = withTimeoutOrNull(settings.simulationPollIntervalMs.coerceAtLeast(300L)) { trigger.receive() }
                triggerSource = if (received != null) CaptureTriggerSource.MQTT_NOTIFY else CaptureTriggerSource.POLL
            }

            // 获取当前批次描述，失败时等待下一轮重试
            val descriptor: SimulatorCapture = try {
                repository.requestSimulatorCapture(settings, clientConfig.deviceId)
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                onEvent(SimulationClientEvent.PullFailed(error.message ?: "拉取失败"))
                continue
            }
            val batchKey = createBatchKey(descriptor)

            // 同一批次只订阅一次，上传失败时保留待上传项继续重试
            if (batchKey == lastBatchKey) {
                val uploading = pendingUpload
                if (uploading != null && settings.autoUploadSimulation) {
                    pendingUpload = uploadCapture(uploading)
                } else {
                    onEvent(SimulationClientEvent.WaitingForBatch(uploadDisabled = uploading != null && !settings.autoUploadSimulation))
                }
                continue
            }

            // 下载新批次图像并记录订阅事件
            val image = try {
                repository.downloadSimulationCapture(clientConfig, descriptor, triggerSource)
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                onEvent(SimulationClientEvent.DownloadFailed(error.message ?: "下载失败"))
                continue
            }
            lastBatchKey = batchKey
            onEvent(SimulationClientEvent.CaptureSubscribed(image, triggerSource))

            // 按配置自动通过 HTTP 上传当前图像
            pendingUpload = image
            if (settings.autoUploadSimulation) {
                pendingUpload = uploadCapture(image)
            }
        }
    }

    // 上传单个模拟图像，失败时返回待重试图像
    private suspend fun uploadCapture(capture: CaptureImage): CaptureImage? {
        return try {
            val uploaded = repository.uploadCapture(settings.receiverUrl, capture)
            onEvent(SimulationClientEvent.UploadSucceeded(uploaded))
            null
        } catch (error: CancellationException) {
            throw error
        } catch (error: Exception) {
            onEvent(SimulationClientEvent.UploadFailed(error.message ?: "上传失败"))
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
