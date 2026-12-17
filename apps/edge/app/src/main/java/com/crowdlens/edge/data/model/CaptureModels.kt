package com.crowdlens.edge.data.model

import org.json.JSONObject

// 保存 Edge 的连接、模拟与相机配置
data class EdgeSettings(
    val simulatorUrl: String = "http://10.0.2.2:8000",
    val receiverUrl: String = "http://10.0.2.2:8000/api/v1/test/uploads",
    val mqttUrl: String = "tcp://10.0.2.2:1883",
    val simulationPollIntervalMs: Long = 1000L,
    val cameraDeviceId: String = "EDGE_001",
    val cameraId: String = "CAM_001",
    val sessionId: String = "SESSION_001",
    val cameraIntervalSeconds: Int = 10,
    val autoUploadSimulation: Boolean = true,
    val autoUploadCamera: Boolean = true,
)

// 保存单个模拟客户端配置
data class SimulationClientConfig(
    val id: String,
    val name: String,
    val deviceId: String,
    val cameraId: String,
    val enabled: Boolean = false,
)

// 标记图像采集的触发来源
enum class CaptureTriggerSource {
    STARTUP,
    MQTT_NOTIFY,
    POLL,
    CAMERA,
}

// 表示一次订阅或拍摄得到的图像记录
data class CaptureImage(
    val captureId: String,
    val filePath: String,
    val thumbnailPath: String,
    val width: Int,
    val height: Int,
    val sizeBytes: Int,
    val sha256: String,
    val deviceId: String,
    val cameraId: String,
    val sessionId: String,
    val sceneId: String,
    val batchId: String,
    val sequence: Long,
    val source: String,
    val calibrationId: String?,
    val capturedAt: String,
    val sourceFrameId: String?,
    val sourceTimestamp: String?,
    val receivedAt: String,
    val triggerSource: CaptureTriggerSource,
)

// 表示一次 HTTP 上传完成后的图像记录
data class UploadedImage(
    val image: CaptureImage,
    val uploadedAt: String,
    val durationMs: Long,
    val serverReceivedAt: String,
    val serverSha256: String?,
)

// 表示 Simulator 返回的当前批次描述
data class SimulatorCapture(
    val baseUrl: String,
    val imageUrl: String,
    val metadata: JSONObject,
)

// 表示 HTTP 接收端返回的公共确认字段
data class UploadResponse(
    val captureId: String,
    val accepted: Boolean,
    val receivedAt: String,
    val sha256: String?,
)

// 表示写入缓存目录后的图像文件信息
data class CaptureImageFile(
    val filePath: String,
    val thumbnailPath: String,
    val width: Int,
    val height: Int,
    val sizeBytes: Int,
    val sha256: String,
)
