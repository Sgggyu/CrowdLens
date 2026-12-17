package com.crowdlens.edge.data.simulation

import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.CaptureTriggerSource
import com.crowdlens.edge.data.model.UploadedImage

// 描述模拟客户端循环产生的业务事件
sealed interface SimulationClientEvent {
    data class PullFailed(val message: String) : SimulationClientEvent
    data class DownloadFailed(val message: String) : SimulationClientEvent
    data class WaitingForBatch(val uploadDisabled: Boolean) : SimulationClientEvent
    data class CaptureSubscribed(val image: CaptureImage, val triggerSource: CaptureTriggerSource) : SimulationClientEvent
    data class UploadSucceeded(val uploaded: UploadedImage) : SimulationClientEvent
    data class UploadFailed(val message: String) : SimulationClientEvent
}
