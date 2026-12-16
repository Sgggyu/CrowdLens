package com.crowdlens.edge.ui.config

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.crowdlens.edge.data.model.EdgeSettings
import com.crowdlens.edge.ui.CaptureViewModel
import com.crowdlens.edge.ui.EdgeUiState
import com.crowdlens.edge.ui.common.EdgeColors
import com.crowdlens.edge.ui.common.SectionHeading
import com.crowdlens.edge.ui.common.SettingField
import com.crowdlens.edge.ui.common.ToggleRow

// 展示合并后的连接、模拟与相机配置页面
@Composable
fun ConfigScreen(state: EdgeUiState, viewModel: CaptureViewModel) {
    val settings = state.settings
    var simulatorUrl by remember(settings.simulatorUrl) { mutableStateOf(settings.simulatorUrl) }
    var receiverUrl by remember(settings.receiverUrl) { mutableStateOf(settings.receiverUrl) }
    var mqttUrl by remember(settings.mqttUrl) { mutableStateOf(settings.mqttUrl) }
    var pollInterval by remember(settings.simulationPollIntervalMs) { mutableStateOf(settings.simulationPollIntervalMs.toString()) }
    var autoSimulation by remember(settings.autoUploadSimulation) { mutableStateOf(settings.autoUploadSimulation) }
    var cameraDeviceId by remember(settings.cameraDeviceId) { mutableStateOf(settings.cameraDeviceId) }
    var cameraId by remember(settings.cameraId) { mutableStateOf(settings.cameraId) }
    var sessionId by remember(settings.sessionId) { mutableStateOf(settings.sessionId) }
    var cameraInterval by remember(settings.cameraIntervalSeconds) { mutableStateOf(settings.cameraIntervalSeconds.toString()) }
    var autoCamera by remember(settings.autoUploadCamera) { mutableStateOf(settings.autoUploadCamera) }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionHeading("配置", "Simulator、HTTP 接收端与相机采集参数")

        // 展示 Simulator 下行与接收端配置
        Card(
            shape = RoundedCornerShape(8.dp),
            colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
            border = BorderStroke(1.dp, EdgeColors.line),
        ) {
            Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("连接与模拟", color = EdgeColors.ink, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                SettingField("Simulator 基础地址", simulatorUrl, "例如 http://192.168.1.20:8000", onValueChange = { simulatorUrl = it })
                SettingField("HTTP 上传接收端 URL", receiverUrl, "阶段一默认 /api/v1/test/uploads", onValueChange = { receiverUrl = it })
                SettingField("MQTT Broker URL", mqttUrl, "例如 tcp://192.168.1.20:1883", onValueChange = { mqttUrl = it })
                SettingField("模拟轮询兜底间隔（毫秒）", pollInterval, "1000", onValueChange = { pollInterval = it })
                ToggleRow(
                    label = "模拟自动 HTTP 上传",
                    description = "订阅到新图片后自动上传到接收端；关闭后仅预览和缓存",
                    checked = autoSimulation,
                    onCheckedChange = { autoSimulation = it },
                )
            }
        }

        // 展示相机设备身份、自动拍照间隔与自动上传开关
        Card(
            shape = RoundedCornerShape(8.dp),
            colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
            border = BorderStroke(1.dp, EdgeColors.line),
        ) {
            Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("手机相机", color = EdgeColors.ink, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                SettingField("相机设备 ID", cameraDeviceId, "EDGE_001", onValueChange = { cameraDeviceId = it })
                SettingField("相机摄像头 ID", cameraId, "CAM_001", onValueChange = { cameraId = it })
                SettingField("采集会话 ID", sessionId, "SESSION_001", onValueChange = { sessionId = it })
                SettingField("自动拍照间隔（秒）", cameraInterval, "10", onValueChange = { cameraInterval = it })
                ToggleRow(
                    label = "相机自动 HTTP 上传",
                    description = "自动或手动拍照后自动通过 HTTP multipart 上传",
                    checked = autoCamera,
                    onCheckedChange = { autoCamera = it },
                )
            }
        }

        // 校验数值并保存配置
        Button(
            onClick = {
                val parsedPoll = pollInterval.trim().toLongOrNull()
                val parsedCameraInterval = cameraInterval.trim().toIntOrNull()
                if (parsedPoll == null || parsedCameraInterval == null || parsedPoll < 300 || parsedCameraInterval < 1) {
                    viewModel.setConfigError("轮询间隔需不小于 300 毫秒，拍照间隔需不小于 1 秒")
                } else {
                    viewModel.saveSettings(
                        EdgeSettings(
                            simulatorUrl = simulatorUrl,
                            receiverUrl = receiverUrl,
                            mqttUrl = mqttUrl,
                            simulationPollIntervalMs = parsedPoll,
                            cameraDeviceId = cameraDeviceId,
                            cameraId = cameraId,
                            sessionId = sessionId,
                            cameraIntervalSeconds = parsedCameraInterval,
                            autoUploadSimulation = autoSimulation,
                            autoUploadCamera = autoCamera,
                        ),
                    )
                }
            },
            modifier = Modifier.fillMaxWidth().height(44.dp),
            shape = RoundedCornerShape(7.dp),
            colors = ButtonDefaults.buttonColors(containerColor = EdgeColors.primary, contentColor = EdgeColors.white),
        ) {
            Text("保存配置", fontSize = 13.sp, fontWeight = FontWeight.Medium)
        }

        // 展示保存结果与校验错误
        state.configMessage?.let { Text(it, color = EdgeColors.primary, fontSize = 12.sp, fontWeight = FontWeight.Medium) }
        state.configError?.let { Text(it, color = EdgeColors.danger, fontSize = 12.sp, fontWeight = FontWeight.Medium) }

        // 展示上下行协议说明
        Card(
            shape = RoundedCornerShape(8.dp),
            colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
            border = BorderStroke(1.dp, EdgeColors.line),
        ) {
            Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text("协议说明", color = EdgeColors.ink, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                Text(
                    "图片只通过 HTTP multipart/form-data 上传，字段为 image 与 metadata（CapturePacket V1）。接收端 URL 可切换到阶段二 Server 的 /api/v1/captures，无需改动上传实现。",
                    color = EdgeColors.muted,
                    fontSize = 11.sp,
                    lineHeight = 16.sp,
                )
                Text(
                    "MQTT 仅用于设备在线状态、批次命令与后续结果通知，不传输图片。",
                    color = EdgeColors.muted,
                    fontSize = 11.sp,
                    lineHeight = 16.sp,
                )
            }
        }
    }
}
