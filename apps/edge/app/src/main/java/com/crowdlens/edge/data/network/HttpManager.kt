package com.crowdlens.edge.data.network

import com.crowdlens.edge.data.model.SimulatorCapture
import com.crowdlens.edge.data.model.UploadResponse
import java.io.File
import java.net.URLEncoder
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import org.json.JSONObject

// 管理 Simulator 数据下行与接收端图像上行
class HttpManager {
    private val httpClient = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .build()

    // 数据下行：Simulator → Edge
    // 获取设备当前同步批次的描述信息
    suspend fun requestNextCapture(simulatorUrl: String, deviceId: String): SimulatorCapture = withContext(Dispatchers.IO) {
        val baseUrl = normalizeBaseUrl(simulatorUrl)
        val request = Request.Builder()
            .url("$baseUrl/api/v1/devices/${encodePath(deviceId)}/next-capture")
            .get()
            .build()
        val response = httpClient.newCall(request).execute()
        response.use {
            val body = it.body?.string().orEmpty()
            if (!it.isSuccessful) {
                throw IllegalStateException("Simulator 返回 HTTP ${it.code}: ${body.take(200)}")
            }

            // 读取源元数据，并兼容批次时间放在顶层响应的 Simulator 实现
            val packet = JSONObject(body)
            val metadata = packet.getJSONObject("metadata")
            val topCapturedAt = packet.optString("captured_at")
            val metadataCapturedAt = metadata.optString("captured_at")
            if (topCapturedAt.isNotBlank() && (metadataCapturedAt.isBlank() || metadataCapturedAt == "null")) {
                metadata.put("captured_at", topCapturedAt)
            }
            SimulatorCapture(baseUrl, resolveUrl(baseUrl, packet.getString("image_url")), metadata)
        }
    }

    // 下载 Simulator 图像 JPEG 字节
    suspend fun downloadImage(imageUrl: String): ByteArray = withContext(Dispatchers.IO) {
        val request = Request.Builder().url(imageUrl).get().build()
        val response = httpClient.newCall(request).execute()
        response.use {
            if (!it.isSuccessful) throw IllegalStateException("图像下载返回 HTTP ${it.code}")
            it.body?.bytes() ?: throw IllegalStateException("图像响应为空")
        }
    }

    // 数据上行：Edge → 接收端/Server
    // 使用 multipart/form-data 上传图像和 CapturePacket V1 元数据
    suspend fun uploadCapture(receiverUrl: String, captureId: String, imageFile: File, metadataJson: String): UploadResponse = withContext(Dispatchers.IO) {
        val body = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("image", "$captureId.jpg", imageFile.asRequestBody("image/jpeg".toMediaType()))
            .addFormDataPart("metadata", metadataJson)
            .build()
        val request = Request.Builder().url(receiverUrl.trim()).post(body).build()
        val response = httpClient.newCall(request).execute()
        response.use {
            val responseBody = it.body?.string().orEmpty()
            if (!it.isSuccessful) {
                throw IllegalStateException("接收端返回 HTTP ${it.code}: ${responseBody.take(200)}")
            }

            // 仅依据公共确认字段判断是否接收成功
            val result = JSONObject(responseBody)
            val responseCaptureId = result.optString("capture_id")
            val receivedAt = result.optString("received_at")
            if (responseCaptureId != captureId || !result.optBoolean("accepted") || receivedAt.isBlank()) {
                throw IllegalStateException("接收端未确认接收")
            }
            UploadResponse(responseCaptureId, true, receivedAt, result.optString("sha256").ifBlank { null })
        }
    }

    // 去除地址首尾空白及末尾斜线
    private fun normalizeBaseUrl(value: String): String = value.trim().trimEnd('/')

    // 将相对路径解析为完整地址
    private fun resolveUrl(baseUrl: String, path: String): String = if (path.startsWith("http")) path else "$baseUrl/${path.trimStart('/')}"

    // 对设备标识进行 URL 路径编码
    private fun encodePath(value: String): String = URLEncoder.encode(value, Charsets.UTF_8.name()).replace("+", "%20")
}
