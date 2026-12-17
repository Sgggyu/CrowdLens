package com.crowdlens.edge.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.crowdlens.edge.data.CaptureRepository
import com.crowdlens.edge.data.camera.CameraCaptureController
import com.crowdlens.edge.data.camera.CameraCaptureEvent
import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.EdgeSettings
import com.crowdlens.edge.data.model.SimulationClientConfig
import com.crowdlens.edge.data.network.MqttDeviceListener
import com.crowdlens.edge.data.simulation.SimulationClientEvent
import com.crowdlens.edge.data.simulation.SimulationClientRunner
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

// 协调模拟客户端、相机采集与配置界面的状态
class CaptureViewModel(application: Application) : AndroidViewModel(application) {
    private val repository = CaptureRepository(application)
    private val mutableState = MutableStateFlow(EdgeUiState())
    private val clientJobs = mutableMapOf<String, Job>()
    private val clientTriggers = mutableMapOf<String, Channel<Unit>>()
    private val cameraController = CameraCaptureController(
        repository = repository,
        scope = viewModelScope,
        readSettings = { mutableState.value.settings },
        onEvent = { event -> handleCameraEvent(event) },
    )

    val state: StateFlow<EdgeUiState> = mutableState.asStateFlow()

    // 恢复本地配置并启动上次启用的模拟客户端
    init {
        val settings = repository.loadEdgeSettings()
        val clients = repository.loadSimulationClients().map { SimulationClientState(config = it) }
        mutableState.value = EdgeUiState(settings = settings, simulationClients = clients)
        repository.setMqttListener(createMqttListener())

        // 恢复启用状态，重复设备 ID 只启动第一个
        val startedDeviceIds = mutableSetOf<String>()
        mutableState.value.simulationClients.filter { it.config.enabled }.forEach { client ->
            if (startedDeviceIds.add(client.config.deviceId)) {
                startSimulationClient(client.config.id)
            } else {
                updateClientRuntime(client.config.id) {
                    it.copy(config = it.config.copy(enabled = false), statusText = "设备 ID 冲突，未启动", lastError = "设备 ID 与其他已启用客户端重复")
                }
            }
        }
        persistSimulationClients()
    }

    // 将 MQTT 事件同步到模拟客户端与相机状态
    private fun createMqttListener(): MqttDeviceListener = object : MqttDeviceListener {
        override fun onMqttConnectionChanged(deviceId: String, connected: Boolean, message: String) {
            viewModelScope.launch {
                updateState { state ->
                    val updatedClients = state.simulationClients.map { client ->
                        if (client.config.deviceId == deviceId) client.copy(mqttConnected = connected) else client
                    }
                    val camera = if (state.settings.cameraDeviceId == deviceId) state.camera.copy(mqttConnected = connected) else state.camera
                    state.copy(simulationClients = updatedClients, camera = camera)
                }
            }
        }

        override fun onMqttBatchCommand(deviceId: String, batchId: String) {
            // 通知对应设备的运行中客户端立即拉取批次
            val clientIds = mutableState.value.simulationClients
                .filter { it.isRunning && it.config.deviceId == deviceId }
                .map { it.config.id }
            clientIds.forEach { clientId -> clientTriggers[clientId]?.trySend(Unit) }
        }
    }

    // 切换底部导航页面
    fun selectSection(section: AppSection) {
        updateState { it.copy(section = section, selectedSimulationClientId = null) }
        if (section == AppSection.CAMERA && !mutableState.value.camera.mqttConnected) {
            viewModelScope.launch { cameraController.connectCameraMqtt() }
        }
    }

    // 打开模拟客户端详情
    fun openSimulationDetail(clientId: String) {
        updateState { it.copy(selectedSimulationClientId = clientId) }
    }

    // 关闭模拟客户端详情
    fun closeSimulationDetail() {
        updateState { it.copy(selectedSimulationClientId = null) }
    }

    // 打开全屏相机详情页
    fun openCameraDetail() {
        updateCamera { it.copy(isDetailVisible = true) }
    }

    // 关闭全屏相机详情页
    fun closeCameraDetail() {
        updateCamera { it.copy(isDetailVisible = false) }
    }

    // 启用或停用指定模拟客户端
    fun setSimulationClientEnabled(clientId: String, enabled: Boolean) {
        val state = mutableState.value
        val client = state.simulationClients.find { it.config.id == clientId } ?: return

        // 检查设备 ID 是否与管理中的其他采集端冲突
        if (enabled) {
            val conflict = state.simulationClients.any { it.config.id != clientId && it.isRunning && it.config.deviceId == client.config.deviceId } ||
                (state.camera.autoCaptureEnabled && state.settings.cameraDeviceId == client.config.deviceId)
            if (conflict) {
                updateClientRuntime(clientId) { it.copy(statusText = "未能启动", lastError = "设备 ID 已被其他运行中的采集端使用") }
                return
            }
        }

        // 保存启用状态并同步启动或停止运行任务
        val updatedConfig = client.config.copy(enabled = enabled)
        updateState { current ->
            current.copy(simulationClients = current.simulationClients.map { item ->
                if (item.config.id == clientId) item.copy(config = updatedConfig) else item
            })
        }
        persistSimulationClients()
        if (enabled) startSimulationClient(clientId) else stopSimulationClient(clientId)
    }

    // 新增模拟客户端配置
    fun addSimulationClient(name: String, deviceId: String, cameraId: String) {
        val trimmedDeviceId = deviceId.trim()
        val trimmedCameraId = cameraId.trim()
        if (trimmedDeviceId.isBlank() || trimmedCameraId.isBlank()) {
            setConfigError("设备 ID 和摄像头 ID 不能为空")
            return
        }
        val config = SimulationClientConfig(
            id = UUID.randomUUID().toString(),
            name = name.trim().ifBlank { "模拟相机" },
            deviceId = trimmedDeviceId,
            cameraId = trimmedCameraId,
            enabled = false,
        )
        updateState { state ->
            state.copy(simulationClients = state.simulationClients + SimulationClientState(config = config), configError = null, configMessage = null)
        }
        persistSimulationClients()
    }

    // 编辑模拟客户端连接信息
    fun updateSimulationClient(clientId: String, name: String, deviceId: String, cameraId: String) {
        val trimmedDeviceId = deviceId.trim()
        val trimmedCameraId = cameraId.trim()
        if (trimmedDeviceId.isBlank() || trimmedCameraId.isBlank()) {
            setConfigError("设备 ID 和摄像头 ID 不能为空")
            return
        }
        val current = mutableState.value.simulationClients.find { it.config.id == clientId } ?: return
        val wasEnabled = current.config.enabled
        if (current.isRunning) stopSimulationClient(clientId)

        // 更新模拟客户端配置并在原来启用时重新启动
        updateState { state ->
            state.copy(
                simulationClients = state.simulationClients.map { item ->
                    if (item.config.id == clientId) {
                        item.copy(config = item.config.copy(name = name.trim().ifBlank { "模拟相机" }, deviceId = trimmedDeviceId, cameraId = trimmedCameraId))
                    } else {
                        item
                    }
                },
                configError = null,
                configMessage = null,
            )
        }
        persistSimulationClients()
        if (wasEnabled) startSimulationClient(clientId)
    }

    // 删除模拟客户端及其运行任务
    fun deleteSimulationClient(clientId: String) {
        mutableState.value.simulationClients.find { it.config.id == clientId } ?: return
        stopSimulationClient(clientId)
        updateState { state ->
            state.copy(
                simulationClients = state.simulationClients.filterNot { it.config.id == clientId },
                selectedSimulationClientId = state.selectedSimulationClientId?.takeUnless { it == clientId },
                configMessage = null,
                configError = null,
            )
        }
        persistSimulationClients()
    }

    // 保存 Edge 配置并重启运行中的采集任务
    fun saveSettings(settings: EdgeSettings) {
        val defaults = EdgeSettings()
        val sanitized = settings.copy(
            simulatorUrl = settings.simulatorUrl.trim().ifBlank { defaults.simulatorUrl },
            receiverUrl = settings.receiverUrl.trim().ifBlank { defaults.receiverUrl },
            mqttUrl = settings.mqttUrl.trim().ifBlank { defaults.mqttUrl },
            simulationPollIntervalMs = settings.simulationPollIntervalMs.coerceAtLeast(300L),
            cameraDeviceId = settings.cameraDeviceId.trim().ifBlank { defaults.cameraDeviceId },
            cameraId = settings.cameraId.trim().ifBlank { defaults.cameraId },
            sessionId = settings.sessionId.trim().ifBlank { defaults.sessionId },
            cameraIntervalSeconds = settings.cameraIntervalSeconds.coerceAtLeast(1),
        )
        repository.saveEdgeSettings(sanitized)
        updateState { it.copy(settings = sanitized, configMessage = "配置已保存", configError = null) }

        // 重启运行中的模拟客户端以应用新的连接配置
        val runningIds = mutableState.value.simulationClients.filter { it.isRunning }.map { it.config.id }
        runningIds.forEach { startSimulationClient(it) }

        // 相机自动采集开启时重新连接 MQTT 状态通道
        if (mutableState.value.camera.autoCaptureEnabled) {
            viewModelScope.launch { cameraController.connectCameraMqtt() }
        }
    }

    // 开启或关闭相机自动拍照
    fun setCameraAutoCapture(enabled: Boolean) {
        val state = mutableState.value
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
        if (enabled) viewModelScope.launch { cameraController.connectCameraMqtt() }
    }

    // 接收 CameraX 拍照文件并自动上传
    fun acceptCameraImage(filePath: String) = cameraController.acceptCameraImage(filePath)

    // 重试相机待上传图像
    fun retryPendingCameraUpload() = cameraController.retryPendingCameraUpload()

    // 记录相机操作错误
    fun setCameraError(message: String) {
        updateCamera { it.copy(statusText = "操作未完成", lastError = message) }
    }

    // 将相机业务事件转换为相机界面状态更新
    private fun handleCameraEvent(event: CameraCaptureEvent) {
        when (event) {
            is CameraCaptureEvent.CaptureFailed -> updateCamera { it.copy(statusText = "操作未完成", lastError = event.message) }
            is CameraCaptureEvent.CaptureCreated -> updateCamera { camera ->
                camera.copy(
                    capturedHistory = (listOf(event.image) + camera.capturedHistory).take(3),
                    capturedCount = camera.capturedCount + 1,
                    statusText = if (event.autoUpload) "已拍摄，正在上传" else "已拍摄 · 自动上传已关闭",
                    lastError = null,
                    pendingUpload = event.image,
                )
            }
            is CameraCaptureEvent.UploadSucceeded -> updateCamera { camera ->
                val uploaded = event.uploaded
                camera.copy(
                    uploadedHistory = (listOf(uploaded) + camera.uploadedHistory.filterNot { it.image.captureId == uploaded.image.captureId }).take(3),
                    uploadedCount = camera.uploadedCount + 1,
                    pendingUpload = camera.pendingUpload?.takeUnless { it.captureId == uploaded.image.captureId },
                    statusText = "上传成功 · ${uploaded.serverReceivedAt}",
                    lastError = null,
                )
            }
            is CameraCaptureEvent.UploadFailed -> updateCamera { camera ->
                camera.copy(
                    statusText = "上传失败，等待重试",
                    lastError = event.message,
                    pendingUpload = camera.pendingUpload ?: event.capture,
                )
            }
            is CameraCaptureEvent.MqttConnectFailed -> updateCamera { it.copy(mqttConnected = false, lastError = event.message) }
        }
    }

    // 更新相机运行状态
    private fun updateCamera(transform: (CameraUiState) -> CameraUiState) {
        updateState { state -> state.copy(camera = transform(state.camera)) }
    }

    // 将模拟客户端业务事件转换为客户端界面状态更新
    private fun handleSimulationEvent(clientId: String, event: SimulationClientEvent) {
        val autoUpload = mutableState.value.settings.autoUploadSimulation
        updateClientRuntime(clientId) { client ->
            when (event) {
                is SimulationClientEvent.PullFailed -> client.copy(statusText = "拉取批次失败，等待重试", lastError = event.message)
                is SimulationClientEvent.DownloadFailed -> client.copy(statusText = "下载图像失败，等待重试", lastError = event.message)
                is SimulationClientEvent.WaitingForBatch -> client.copy(
                    statusText = if (event.uploadDisabled) "等待新批次 · 自动上传已关闭" else "等待新批次",
                    lastError = null,
                )
                is SimulationClientEvent.CaptureSubscribed -> client.copy(
                    subscribedHistory = (listOf(event.image) + client.subscribedHistory.filterNot { it.captureId == event.image.captureId }).take(3),
                    subscribedCount = client.subscribedCount + 1,
                    lastTrigger = event.triggerSource,
                    statusText = if (autoUpload) "已订阅，正在上传" else "已订阅 · 自动上传已关闭",
                    lastError = null,
                )
                is SimulationClientEvent.UploadSucceeded -> {
                    val uploaded = event.uploaded
                    client.copy(
                        uploadedHistory = (listOf(uploaded) + client.uploadedHistory.filterNot { it.image.captureId == uploaded.image.captureId }).take(3),
                        uploadedCount = client.uploadedCount + 1,
                        statusText = "上传成功 · ${uploaded.serverReceivedAt}",
                        lastError = null,
                    )
                }
                is SimulationClientEvent.UploadFailed -> client.copy(statusText = "上传失败，等待重试", lastError = event.message)
            }
        }
    }

    // 启动单个模拟客户端的运行任务
    private fun startSimulationClient(clientId: String) {
        val client = mutableState.value.simulationClients.find { it.config.id == clientId } ?: return
        cancelSimulationClientTasks(clientId)
        val trigger = Channel<Unit>(Channel.CONFLATED)
        clientTriggers[clientId] = trigger
        updateClientRuntime(clientId) { it.copy(isRunning = true, mqttConnected = false, statusText = "正在启动", lastError = null) }

        // 连接 MQTT 以接收该设备的批次通知
        viewModelScope.launch {
            try {
                repository.connectMqttDevice(mutableState.value.settings, client.config.deviceId)
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                updateClientRuntime(clientId) { it.copy(lastError = error.message ?: "MQTT 连接失败") }
            }
        }

        // 启动独立拉取、上传与重试循环
        val runner = SimulationClientRunner(
            repository = repository,
            clientConfig = client.config,
            settings = mutableState.value.settings,
            trigger = trigger,
            onEvent = { event -> handleSimulationEvent(clientId, event) },
        )
        clientJobs[clientId] = viewModelScope.launch {
            runner.run()
        }
    }

    // 取消模拟客户端任务并断开 MQTT
    private fun stopSimulationClient(clientId: String, disconnectMqtt: Boolean = true) {
        cancelSimulationClientTasks(clientId)
        val deviceId = mutableState.value.simulationClients.find { it.config.id == clientId }?.config?.deviceId
        if (disconnectMqtt && deviceId != null) {
            viewModelScope.launch {
                runCatching { repository.disconnectMqttDevice(deviceId) }
            }
        }
        updateClientRuntime(clientId) { it.copy(isRunning = false, mqttConnected = false, statusText = "已停止", lastError = null) }
    }

    // 取消指定客户端的协程与触发通道
    private fun cancelSimulationClientTasks(clientId: String) {
        clientJobs.remove(clientId)?.cancel()
        clientTriggers.remove(clientId)
    }

    // 更新指定模拟客户端的运行状态
    private fun updateClientRuntime(clientId: String, transform: (SimulationClientState) -> SimulationClientState) {
        updateState { state ->
            state.copy(simulationClients = state.simulationClients.map { client ->
                if (client.config.id == clientId) transform(client) else client
            })
        }
    }

    // 更新界面状态并清理不再引用的缓存图像
    private fun updateState(transform: (EdgeUiState) -> EdgeUiState) {
        val oldState = mutableState.value
        mutableState.update(transform)
        cleanupUnusedImages(oldState, mutableState.value)
    }

    // 删除已经从界面队列移除的缓存图像文件
    private fun cleanupUnusedImages(oldState: EdgeUiState, newState: EdgeUiState) {
        val oldImages = collectImages(oldState)
        val newPaths = collectImages(newState).flatMap { listOf(it.filePath, it.thumbnailPath) }.toSet()
        oldImages.forEach { image ->
            if (image.filePath !in newPaths) repository.deleteImageFile(image)
        }
    }

    // 收集当前界面上所有引用的图像记录
    private fun collectImages(state: EdgeUiState): List<CaptureImage> {
        val images = mutableListOf<CaptureImage>()
        state.simulationClients.forEach { client ->
            images.addAll(client.subscribedHistory)
            images.addAll(client.uploadedHistory.map { it.image })
        }
        images.addAll(state.camera.capturedHistory)
        images.addAll(state.camera.uploadedHistory.map { it.image })
        state.camera.pendingUpload?.let { images.add(it) }
        return images
    }

    // 持久化当前模拟客户端列表
    private fun persistSimulationClients() {
        repository.saveSimulationClients(mutableState.value.simulationClients.map { it.config })
    }

    // 记录配置错误
    fun setConfigError(message: String) {
        updateState { it.copy(configMessage = null, configError = message) }
    }

    // 释放运行任务与 MQTT 连接
    override fun onCleared() {
        clientJobs.values.forEach { it.cancel() }
        clientJobs.clear()
        clientTriggers.clear()
        repository.close()
        super.onCleared()
    }
}
