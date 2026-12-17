package com.crowdlens.edge.data.camera

import com.crowdlens.edge.data.CaptureRepository
import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.EdgeSettings
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

// 管理相机拍摄记录、串行 HTTP 上传与 MQTT 状态通道
class CameraCaptureController(
    private val repository: CaptureRepository,
    private val scope: CoroutineScope,
    private val readSettings: () -> EdgeSettings,
    private val onEvent: (CameraCaptureEvent) -> Unit,
) {
    private var isCameraUploading = false
    private var pendingCapture: CaptureImage? = null

    // 创建拍摄记录并按配置自动上传
    fun acceptCameraImage(filePath: String) {
        val settings = readSettings()
        val capture = try {
            repository.createCameraCapture(filePath, settings)
        } catch (error: Exception) {
            onEvent(CameraCaptureEvent.CaptureFailed(error.message ?: "拍照失败"))
            return
        }

        // 保存待上传项并通知拍摄完成
        pendingCapture = capture
        onEvent(CameraCaptureEvent.CaptureCreated(capture, settings.autoUploadCamera))
        if (settings.autoUploadCamera) startCameraUpload(capture)
    }

    // 重试待上传的相机图像
    fun retryPendingCameraUpload() {
        if (!readSettings().autoUploadCamera) return
        val pending = pendingCapture ?: return
        startCameraUpload(pending)
    }

    // 连接相机设备的 MQTT 状态通道
    suspend fun connectCameraMqtt() {
        val settings = readSettings()
        try {
            repository.connectMqttDevice(settings, settings.cameraDeviceId)
        } catch (error: CancellationException) {
            throw error
        } catch (error: Exception) {
            onEvent(CameraCaptureEvent.MqttConnectFailed(error.message ?: "MQTT 连接失败"))
        }
    }

    // 串行上传相机图像并按结果通知状态
    private fun startCameraUpload(capture: CaptureImage) {
        if (isCameraUploading) return
        isCameraUploading = true
        scope.launch {
            var shouldContinue = true
            try {
                val settings = readSettings()
                val uploaded = repository.uploadCapture(settings.receiverUrl, capture)
                if (pendingCapture?.captureId == capture.captureId) pendingCapture = null
                onEvent(CameraCaptureEvent.UploadSucceeded(uploaded))
            } catch (error: CancellationException) {
                shouldContinue = false
                throw error
            } catch (error: Exception) {
                if (pendingCapture == null) pendingCapture = capture
                onEvent(CameraCaptureEvent.UploadFailed(error.message ?: "上传失败", capture))
            } finally {
                isCameraUploading = false

                // 上传期间产生新照片时继续上传最新待传项
                if (shouldContinue) {
                    val pending = pendingCapture
                    val autoUpload = readSettings().autoUploadCamera
                    if (pending != null && pending.captureId != capture.captureId && autoUpload) {
                        startCameraUpload(pending)
                    }
                }
            }
        }
    }
}
