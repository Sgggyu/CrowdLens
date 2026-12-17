package com.crowdlens.edge.ui

import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.CaptureTriggerSource
import com.crowdlens.edge.data.model.EdgeSettings
import com.crowdlens.edge.data.model.SimulationClientConfig
import com.crowdlens.edge.data.model.UploadedImage

// 标记底部导航页面
enum class AppSection { SIMULATION, CAMERA, CONFIG }

// 保存单个模拟客户端的运行状态与最近图片队列
data class SimulationClientState(
    val config: SimulationClientConfig,
    val isRunning: Boolean = false,
    val statusText: String = "已停止",
    val lastError: String? = null,
    val mqttConnected: Boolean = false,
    val subscribedHistory: List<CaptureImage> = emptyList(),
    val uploadedHistory: List<UploadedImage> = emptyList(),
    val subscribedCount: Int = 0,
    val uploadedCount: Int = 0,
    val lastTrigger: CaptureTriggerSource? = null,
)

// 保存相机实拍页面的运行状态与最近图片队列
data class CameraUiState(
    val autoCaptureEnabled: Boolean = false,
    val statusText: String = "相机未启动",
    val lastError: String? = null,
    val mqttConnected: Boolean = false,
    val capturedHistory: List<CaptureImage> = emptyList(),
    val uploadedHistory: List<UploadedImage> = emptyList(),
    val capturedCount: Int = 0,
    val uploadedCount: Int = 0,
    val pendingUpload: CaptureImage? = null,
    val isDetailVisible: Boolean = false,
)

// 保存 Edge 应用的完整界面状态
data class EdgeUiState(
    val settings: EdgeSettings = EdgeSettings(),
    val section: AppSection = AppSection.SIMULATION,
    val simulationClients: List<SimulationClientState> = emptyList(),
    val selectedSimulationClientId: String? = null,
    val camera: CameraUiState = CameraUiState(),
    val configMessage: String? = null,
    val configError: String? = null,
)
