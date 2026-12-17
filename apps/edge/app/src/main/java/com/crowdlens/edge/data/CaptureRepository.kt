package com.crowdlens.edge.data

import android.content.Context
import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.CaptureTriggerSource
import com.crowdlens.edge.data.model.EdgeSettings
import com.crowdlens.edge.data.model.SimulationClientConfig
import com.crowdlens.edge.data.model.SimulatorCapture
import com.crowdlens.edge.data.model.UploadedImage
import com.crowdlens.edge.data.network.HttpManager
import com.crowdlens.edge.data.network.MqttDeviceListener
import com.crowdlens.edge.data.network.MqttManager
import com.crowdlens.edge.data.protocol.CapturePacketBuilder
import com.crowdlens.edge.data.storage.ImageFileManager
import com.crowdlens.edge.data.storage.SettingsStore
import java.io.File
import java.time.Instant
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject

// 封装 Edge 的配置、图像采集、上行与下行数据接口
class CaptureRepository(context: Context) {
    private val settingsStore = SettingsStore(context)
    private val httpManager = HttpManager()
    private val mqttManager = MqttManager()
    private val imageFileManager = ImageFileManager(context)
    private val mqttMutex = Mutex()

    // 配置缓存
    fun loadEdgeSettings(): EdgeSettings = settingsStore.loadEdgeSettings()

    // 保存 Edge 配置
    fun saveEdgeSettings(settings: EdgeSettings) = settingsStore.saveEdgeSettings(settings)

    // 读取模拟客户端列表
    fun loadSimulationClients(): List<SimulationClientConfig> = settingsStore.loadSimulationClients()

    // 保存模拟客户端列表
    fun saveSimulationClients(clients: List<SimulationClientConfig>) = settingsStore.saveSimulationClients(clients)

    // 数据下行：Simulator → Edge
    // 获取指定设备当前批次信息
    suspend fun requestSimulatorCapture(settings: EdgeSettings, deviceId: String): SimulatorCapture {
        return httpManager.requestNextCapture(settings.simulatorUrl, deviceId)
    }

    // 下载模拟图像并构建带源元数据的图像记录
    suspend fun downloadSimulationCapture(
        client: SimulationClientConfig,
        capture: SimulatorCapture,
        triggerSource: CaptureTriggerSource,
    ): CaptureImage {
        val bytes = httpManager.downloadImage(capture.imageUrl)
        val file = imageFileManager.createSimulationImageFile(bytes)
        val metadata = capture.metadata
        return CaptureImage(
            captureId = UUID.randomUUID().toString(),
            filePath = file.filePath,
            thumbnailPath = file.thumbnailPath,
            width = file.width,
            height = file.height,
            sizeBytes = file.sizeBytes,
            sha256 = file.sha256,
            deviceId = client.deviceId,
            cameraId = client.cameraId,
            sessionId = readText(metadata, "session_id", "SESSION_WILDTRACK"),
            sceneId = readText(metadata, "scene_id", "SCENE_ETH"),
            batchId = readText(metadata, "batch_id", "BATCH_UNKNOWN"),
            sequence = metadata.optLong("sequence", 0L).coerceAtLeast(0L),
            source = "simulation",
            calibrationId = readNullableText(metadata, "calibration_id"),
            capturedAt = readText(metadata, "captured_at", Instant.now().toString()),
            sourceFrameId = readNullableText(metadata, "source_frame_id"),
            sourceTimestamp = readNullableText(metadata, "source_timestamp"),
            receivedAt = Instant.now().toString(),
            triggerSource = triggerSource,
        )
    }

    // 数据上行：Edge → 接收端/Server
    // 按 CapturePacket V1 上传图像记录
    suspend fun uploadCapture(receiverUrl: String, capture: CaptureImage): UploadedImage {
        val metadataJson = CapturePacketBuilder.createMetadataJson(capture)
        val startedAt = System.nanoTime()
        val response = httpManager.uploadCapture(receiverUrl, capture.captureId, File(capture.filePath), metadataJson)
        val durationMs = (System.nanoTime() - startedAt) / 1_000_000
        return UploadedImage(
            image = capture,
            uploadedAt = Instant.now().toString(),
            durationMs = durationMs,
            serverReceivedAt = response.receivedAt,
            serverSha256 = response.sha256,
        )
    }

    // 相机采集
    // 读取 CameraX 拍照文件并构建相机图像记录
    fun createCameraCapture(filePath: String, settings: EdgeSettings): CaptureImage {
        val file = imageFileManager.createCameraImageFile(filePath)
        val nowMillis = System.currentTimeMillis()
        val now = Instant.now().toString()
        return CaptureImage(
            captureId = UUID.randomUUID().toString(),
            filePath = file.filePath,
            thumbnailPath = file.thumbnailPath,
            width = file.width,
            height = file.height,
            sizeBytes = file.sizeBytes,
            sha256 = file.sha256,
            deviceId = settings.cameraDeviceId,
            cameraId = settings.cameraId,
            sessionId = settings.sessionId,
            sceneId = "SCENE_ETH",
            batchId = "CAMERA_${settings.cameraDeviceId}_$nowMillis",
            sequence = nowMillis,
            source = "camera",
            calibrationId = null,
            capturedAt = now,
            sourceFrameId = null,
            sourceTimestamp = null,
            receivedAt = now,
            triggerSource = CaptureTriggerSource.CAMERA,
        )
    }

    // MQTT 轻量消息通道
    // 设置 MQTT 事件监听器
    fun setMqttListener(listener: MqttDeviceListener?) = mqttManager.setListener(listener)

    // 连接指定设备的 MQTT 客户端
    suspend fun connectMqttDevice(settings: EdgeSettings, deviceId: String) {
        mqttMutex.withLock {
            withContext(Dispatchers.IO) {
                mqttManager.connectDevice(settings.mqttUrl, deviceId)
            }
        }
    }

    // 断开指定设备的 MQTT 客户端
    suspend fun disconnectMqttDevice(deviceId: String) {
        mqttMutex.withLock {
            withContext(Dispatchers.IO) {
                mqttManager.disconnectDevice(deviceId)
            }
        }
    }

    // 释放全部 MQTT 连接
    fun close() {
        mqttManager.disconnectAll()
    }

    // 删除不再被界面引用的缓存图像文件
    fun deleteImageFile(image: CaptureImage) {
        imageFileManager.deleteImageFile(image)
    }

    // 读取元数据文本字段，空值与 null 字符串返回默认值
    private fun readText(metadata: JSONObject, key: String, defaultValue: String): String {
        val value = metadata.optString(key)
        return if (value.isBlank() || value == "null") defaultValue else value
    }

    // 读取元数据可选文本字段
    private fun readNullableText(metadata: JSONObject, key: String): String? {
        val value = metadata.optString(key)
        return value.takeUnless { it.isBlank() || it == "null" }
    }
}
