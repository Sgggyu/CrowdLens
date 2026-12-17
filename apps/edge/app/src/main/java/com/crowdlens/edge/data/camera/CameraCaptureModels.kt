package com.crowdlens.edge.data.camera

import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.UploadedImage

// 描述相机采集与上传过程中产生的业务事件
sealed interface CameraCaptureEvent {
    data class CaptureFailed(val message: String) : CameraCaptureEvent
    data class CaptureCreated(val image: CaptureImage, val autoUpload: Boolean) : CameraCaptureEvent
    data class UploadSucceeded(val uploaded: UploadedImage) : CameraCaptureEvent
    data class UploadFailed(val message: String, val capture: CaptureImage) : CameraCaptureEvent
    data class MqttConnectFailed(val message: String) : CameraCaptureEvent
}
