package com.crowdlens.edge.ui.camera

import com.crowdlens.edge.data.CaptureRepository
import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.ui.CameraUiState
import com.crowdlens.edge.ui.EdgeUiState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

// 管理相机自动拍照开关、图像记录与串行上传
class CameraCaptureController(
    private val repository: CaptureRepository,
    private val scope: CoroutineScope,
    private val readState: () -> EdgeUiState,
    private val updateState: ((EdgeUiState) -> EdgeUiState) -> Unit,
) {
    private var isCameraUploading = false

    // 开启或关闭相机自动拍照
    fun setCameraAutoCapture(enabled: Boolean) {
        val state = readState()
        if (enabled) {
            val conflict = state.simulationClients.any { it.isRunning && it.config.deviceId == state.settings.cameraDeviceId }
            if (conflict) {
                updateCamera { it.copy(autoCaptureEnabled = false, statusText = "未能开启自动拍照", lastError = "相机设备 ID 与运行中的模拟客户端冲突") }
                return
            }
        }
        updateCamera {
            it.copy(
                autoCaptureEnabled = enabled,
                statusText = if (enabled) "自动拍摄已开启" else "自动拍摄已关闭",
                lastError = null,
            )
        }
        if (enabled) scope.launch { connectCameraMqtt() }
    }

    // 接收 CameraX 拍照文件并自动上传
    fun acceptCameraImage(filePath: String) {
        val settings = readState().settings
        val capture = try {
            repository.createCameraCapture(filePath, settings)
        } catch (error: Exception) {
            setCameraError(error.message ?: "拍照失败")
            return
        }

        // 更新最近拍摄队列
        updateCamera { camera ->
            camera.copy(
                capturedHistory = (listOf(capture) + camera.capturedHistory).take(3),
                capturedCount = camera.capturedCount + 1,
                statusText = if (settings.autoUploadCamera) "已拍摄，正在上传" else "已拍摄 · 自动上传已关闭",
                lastError = null,
                pendingUpload = capture,
            )
        }
        if (settings.autoUploadCamera) startCameraUpload(capture)
    }

    // 重试相机待上传图像
    fun retryPendingCameraUpload() {
        if (!readState().settings.autoUploadCamera) return
        val pending = readState().camera.pendingUpload ?: return
        startCameraUpload(pending)
    }

    // 记录相机操作错误
    fun setCameraError(message: String) {
        updateCamera { it.copy(statusText = "操作未完成", lastError = message) }
    }

    // 连接相机设备的 MQTT 状态通道
    suspend fun connectCameraMqtt() {
        val settings = readState().settings
        try {
            repository.connectMqttDevice(settings, settings.cameraDeviceId)
        } catch (error: CancellationException) {
            throw error
        } catch (error: Exception) {
            updateCamera { it.copy(mqttConnected = false, lastError = error.message ?: "MQTT 连接失败") }
        }
    }

    // 串行上传相机图像并在成功后更新上传队列
    private fun startCameraUpload(capture: CaptureImage) {
        if (isCameraUploading) return
        isCameraUploading = true
        scope.launch {
            var shouldContinue = true
            try {
                val settings = readState().settings
                val uploaded = repository.uploadCapture(settings.receiverUrl, capture)
                updateCamera { camera ->
                    camera.copy(
                        uploadedHistory = (listOf(uploaded) + camera.uploadedHistory.filterNot { it.image.captureId == uploaded.image.captureId }).take(3),
                        uploadedCount = camera.uploadedCount + 1,
                        pendingUpload = camera.pendingUpload?.takeUnless { it.captureId == capture.captureId },
                        statusText = "上传成功 · ${uploaded.serverReceivedAt}",
                        lastError = null,
                    )
                }
            } catch (error: CancellationException) {
                shouldContinue = false
                throw error
            } catch (error: Exception) {
                updateCamera { camera ->
                    camera.copy(
                        statusText = "上传失败，等待重试",
                        lastError = error.message ?: "上传失败",
                        pendingUpload = camera.pendingUpload ?: capture,
                    )
                }
            } finally {
                isCameraUploading = false

                // 上传期间产生更新照片时继续上传最新待传项
                if (shouldContinue) {
                    val pending = readState().camera.pendingUpload
                    val autoUpload = readState().settings.autoUploadCamera
                    if (pending != null && pending.captureId != capture.captureId && autoUpload) {
                        startCameraUpload(pending)
                    }
                }
            }
        }
    }

    // 更新相机运行状态
    private fun updateCamera(transform: (CameraUiState) -> CameraUiState) {
        updateState { state -> state.copy(camera = transform(state.camera)) }
    }
}
