package com.crowdlens.edge.data.protocol

import com.crowdlens.edge.data.model.CaptureImage
import java.time.Instant
import org.json.JSONObject

// 构建 CapturePacket V1 上传元数据
object CapturePacketBuilder {
    // 根据图像记录生成上传使用的 CapturePacket V1 JSON
    fun createMetadataJson(capture: CaptureImage): String {
        val metadata = JSONObject()
            .put("schema_version", "1.0")
            .put("capture_id", capture.captureId)
            .put("session_id", capture.sessionId)
            .put("scene_id", capture.sceneId)
            .put("device_id", capture.deviceId)
            .put("camera_id", capture.cameraId)
            .put("batch_id", capture.batchId)
            .put("sequence", capture.sequence)
            .put("source", capture.source)
            .put("calibration_id", capture.calibrationId ?: JSONObject.NULL)
            .put("captured_at", capture.capturedAt)
            .put("sent_at", Instant.now().toString())
            .put("source_frame_id", capture.sourceFrameId ?: JSONObject.NULL)
            .put("source_timestamp", capture.sourceTimestamp ?: JSONObject.NULL)
            .put("image", JSONObject().put("width", capture.width).put("height", capture.height).put("format", "jpeg"))
        return metadata.toString()
    }
}
