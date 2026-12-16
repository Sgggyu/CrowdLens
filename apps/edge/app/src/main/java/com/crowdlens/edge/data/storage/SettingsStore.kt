package com.crowdlens.edge.data.storage

import android.content.Context
import com.crowdlens.edge.data.model.EdgeSettings
import com.crowdlens.edge.data.model.SimulationClientConfig
import org.json.JSONArray
import org.json.JSONObject

// 管理 Edge 本地配置与模拟客户端列表的持久化
class SettingsStore(context: Context) {
    private val preferences = context.applicationContext.getSharedPreferences("crowdlens_edge", Context.MODE_PRIVATE)

    // 读取 Edge 连接、模拟与相机配置
    fun loadEdgeSettings(): EdgeSettings {
        val defaults = EdgeSettings()
        return EdgeSettings(
            simulatorUrl = preferences.getString("simulatorUrl", defaults.simulatorUrl) ?: defaults.simulatorUrl,
            receiverUrl = preferences.getString("receiverUrl", defaults.receiverUrl) ?: defaults.receiverUrl,
            mqttUrl = preferences.getString("mqttUrl", defaults.mqttUrl) ?: defaults.mqttUrl,
            simulationPollIntervalMs = preferences.getLong("simulationPollIntervalMs", defaults.simulationPollIntervalMs),
            cameraDeviceId = preferences.getString("cameraDeviceId", preferences.getString("deviceId", defaults.cameraDeviceId)) ?: defaults.cameraDeviceId,
            cameraId = preferences.getString("cameraId", defaults.cameraId) ?: defaults.cameraId,
            sessionId = preferences.getString("sessionId", defaults.sessionId) ?: defaults.sessionId,
            cameraIntervalSeconds = preferences.getInt("cameraIntervalSeconds", defaults.cameraIntervalSeconds),
            autoUploadSimulation = preferences.getBoolean("autoUploadSimulation", defaults.autoUploadSimulation),
            autoUploadCamera = preferences.getBoolean("autoUploadCamera", defaults.autoUploadCamera),
        )
    }

    // 保存 Edge 配置
    fun saveEdgeSettings(settings: EdgeSettings) {
        preferences.edit()
            .putString("simulatorUrl", settings.simulatorUrl)
            .putString("receiverUrl", settings.receiverUrl)
            .putString("mqttUrl", settings.mqttUrl)
            .putLong("simulationPollIntervalMs", settings.simulationPollIntervalMs)
            .putString("cameraDeviceId", settings.cameraDeviceId)
            .putString("cameraId", settings.cameraId)
            .putString("sessionId", settings.sessionId)
            .putInt("cameraIntervalSeconds", settings.cameraIntervalSeconds)
            .putBoolean("autoUploadSimulation", settings.autoUploadSimulation)
            .putBoolean("autoUploadCamera", settings.autoUploadCamera)
            .apply()
    }

    // 读取模拟客户端列表，缺失时返回与 Simulator 默认映射一致的三路客户端
    fun loadSimulationClients(): List<SimulationClientConfig> {
        val raw = preferences.getString("simulationClients", null) ?: return createDefaultClients()
        return runCatching {
            val array = JSONArray(raw)
            buildList {
                for (index in 0 until array.length()) {
                    val item = array.getJSONObject(index)
                    add(
                        SimulationClientConfig(
                            id = item.getString("id"),
                            name = item.optString("name", "模拟相机"),
                            deviceId = item.getString("deviceId"),
                            cameraId = item.getString("cameraId"),
                            enabled = item.optBoolean("enabled", false),
                        ),
                    )
                }
            }
        }.getOrElse { createDefaultClients() }
    }

    // 保存模拟客户端列表
    fun saveSimulationClients(clients: List<SimulationClientConfig>) {
        val array = JSONArray()
        clients.forEach { client ->
            array.put(
                JSONObject()
                    .put("id", client.id)
                    .put("name", client.name)
                    .put("deviceId", client.deviceId)
                    .put("cameraId", client.cameraId)
                    .put("enabled", client.enabled),
            )
        }
        preferences.edit().putString("simulationClients", array.toString()).apply()
    }

    // 创建默认三路 WILDTRACK 模拟客户端配置
    private fun createDefaultClients(): List<SimulationClientConfig> = listOf(
        SimulationClientConfig("sim-c2", "模拟相机 1", "EDGE_002", "CAM_002"),
        SimulationClientConfig("sim-c5", "模拟相机 2", "EDGE_005", "CAM_005"),
        SimulationClientConfig("sim-c6", "模拟相机 3", "EDGE_006", "CAM_006"),
    )
}
