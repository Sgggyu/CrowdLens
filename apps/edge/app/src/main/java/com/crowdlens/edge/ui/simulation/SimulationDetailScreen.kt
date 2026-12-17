package com.crowdlens.edge.ui.simulation

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.crowdlens.edge.data.model.CaptureTriggerSource
import com.crowdlens.edge.ui.CaptureViewModel
import com.crowdlens.edge.ui.EdgeUiState
import com.crowdlens.edge.ui.SimulationClientState
import com.crowdlens.edge.ui.common.EdgeColors
import com.crowdlens.edge.ui.common.ImagePreviewCard
import com.crowdlens.edge.ui.common.StatusCard
import com.crowdlens.edge.ui.common.StatusPill
import com.crowdlens.edge.ui.common.ThumbnailMatrix

// 展示单个模拟客户端的订阅与上传运行详情
@Composable
fun SimulationDetailScreen(state: EdgeUiState, viewModel: CaptureViewModel) {
    val client = state.simulationClients.find { it.config.id == state.selectedSimulationClientId } ?: return
    var tabIndex by remember(client.config.id) { mutableStateOf(0) }
    BackHandler { viewModel.closeSimulationDetail() }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        // 展示返回入口、客户端身份与运行开关状态
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = viewModel::closeSimulationDetail) {
                Icon(Icons.AutoMirrored.Outlined.ArrowBack, "返回", Modifier.size(20.dp), tint = EdgeColors.ink)
            }
            Column(Modifier.weight(1f)) {
                Text(client.config.name, color = EdgeColors.ink, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                Text("${client.config.deviceId} · ${client.config.cameraId}", color = EdgeColors.muted, fontSize = 11.sp)
            }
            StatusPill(if (client.isRunning) "运行中" else "已停止", active = client.isRunning)
        }

        // 展示当前运行状态与统计信息
        StatusCard(
            statusText = client.statusText,
            detailText = "MQTT ${if (client.mqttConnected) "已连接" else "未连接"} · 累计订阅 ${client.subscribedCount} · 累计上传 ${client.uploadedCount} · 最近触发 ${client.lastTrigger?.let(::describeTriggerSource) ?: "—"}",
            errorText = client.lastError,
        )

        // 切换订阅视图与上传视图
        TabRow(selectedTabIndex = tabIndex, containerColor = EdgeColors.white) {
            Tab(
                selected = tabIndex == 0,
                onClick = { tabIndex = 0 },
                text = { Text("订阅", fontSize = 12.sp, fontWeight = if (tabIndex == 0) FontWeight.SemiBold else FontWeight.Normal) },
                selectedContentColor = EdgeColors.primary,
                unselectedContentColor = EdgeColors.muted,
            )
            Tab(
                selected = tabIndex == 1,
                onClick = { tabIndex = 1 },
                text = { Text("上传", fontSize = 12.sp, fontWeight = if (tabIndex == 1) FontWeight.SemiBold else FontWeight.Normal) },
                selectedContentColor = EdgeColors.primary,
                unselectedContentColor = EdgeColors.muted,
            )
        }

        if (tabIndex == 0) {
            SubscriptionTab(client)
        } else {
            UploadTab(client, autoUpload = state.settings.autoUploadSimulation, receiverUrl = state.settings.receiverUrl)
        }
    }
}

// 展示当前订阅图像、订阅详情与最近缓存队列
@Composable
private fun SubscriptionTab(client: SimulationClientState) {
    val latest = client.subscribedHistory.firstOrNull()
    ImagePreviewCard(
        image = latest,
        title = latest?.let { "当前订阅 · ${it.batchId}" } ?: "当前订阅",
        subtitle = latest?.let { "源帧 ${it.sourceFrameId ?: "—"} · ${it.width} × ${it.height} · ${it.sizeBytes} B" } ?: "等待 Simulator 下发图像",
    )
    if (latest != null) {
        Card(
            shape = RoundedCornerShape(8.dp),
            colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
            border = BorderStroke(1.dp, EdgeColors.line),
        ) {
            Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("订阅详情", color = EdgeColors.ink, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                DetailInfoLine("触发来源", describeTriggerSource(latest.triggerSource))
                DetailInfoLine("采集时间", latest.capturedAt)
                DetailInfoLine("接收时间", latest.receivedAt)
                DetailInfoLine("会话 / 场景", "${latest.sessionId} / ${latest.sceneId}")
                DetailInfoLine("设备 / 摄像头", "${latest.deviceId} / ${latest.cameraId}")
                DetailInfoLine("标定引用", latest.calibrationId ?: "无")
                DetailInfoLine("顺序 / 源帧", "${latest.sequence} / ${latest.sourceFrameId ?: "—"}")
            }
        }
    }
    ThumbnailMatrix("订阅缓存队列", client.subscribedHistory, "尚未订阅图片")
}

// 展示 HTTP 上传状态、当前上传图像与最近上传队列
@Composable
private fun UploadTab(client: SimulationClientState, autoUpload: Boolean, receiverUrl: String) {
    val latest = client.uploadedHistory.firstOrNull()
    Card(
        shape = RoundedCornerShape(8.dp),
        colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
        border = BorderStroke(1.dp, EdgeColors.line),
    ) {
        Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("HTTP 自动上传", color = EdgeColors.ink, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
            Text(
                if (autoUpload) "已开启 · 接收端 $receiverUrl" else "已关闭 · 当前仅订阅不发送",
                color = if (autoUpload) EdgeColors.primary else EdgeColors.muted,
                fontSize = 11.sp,
                lineHeight = 15.sp,
            )
            if (latest != null) {
                Spacer(Modifier.height(2.dp))
                DetailInfoLine("接收端时间", latest.serverReceivedAt)
                DetailInfoLine("上传耗时 / 大小", "${latest.durationMs} ms / ${latest.image.sizeBytes} B")
                DetailInfoLine("SHA-256", latest.serverSha256 ?: latest.image.sha256)
            }
            if (!client.lastError.isNullOrBlank()) {
                Text("错误：${client.lastError}", color = EdgeColors.danger, fontSize = 11.sp, lineHeight = 15.sp)
            }
        }
    }
    ImagePreviewCard(
        image = latest?.image,
        title = latest?.let { "当前上传 · ${it.image.batchId}" } ?: "当前上传",
        subtitle = latest?.let { "HTTP ${it.durationMs} ms · ${it.image.width} × ${it.image.height}" } ?: "尚无上传记录",
    )
    ThumbnailMatrix("上传队列", client.uploadedHistory.map { it.image }, "尚无上传图片")
}

// 将触发来源枚举转换为界面文案
private fun describeTriggerSource(source: CaptureTriggerSource): String = when (source) {
    CaptureTriggerSource.STARTUP -> "启动拉取"
    CaptureTriggerSource.MQTT_NOTIFY -> "MQTT 批次通知"
    CaptureTriggerSource.POLL -> "定时轮询"
    CaptureTriggerSource.CAMERA -> "相机拍摄"
}

// 展示一条详情字段
@Composable
private fun DetailInfoLine(label: String, value: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(label, color = EdgeColors.muted, fontSize = 11.sp, modifier = Modifier.width(86.dp))
        Text(value, color = EdgeColors.ink, fontSize = 11.sp, lineHeight = 15.sp, modifier = Modifier.weight(1f))
    }
}
