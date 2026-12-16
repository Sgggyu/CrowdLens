package com.crowdlens.edge.ui.simulation

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.crowdlens.edge.data.model.SimulationClientConfig
import com.crowdlens.edge.ui.CaptureViewModel
import com.crowdlens.edge.ui.EdgeUiState
import com.crowdlens.edge.ui.SimulationClientState
import com.crowdlens.edge.ui.common.EdgeColors
import com.crowdlens.edge.ui.common.SectionHeading
import com.crowdlens.edge.ui.common.SettingField
import com.crowdlens.edge.ui.common.SmallImage

// 展示模拟客户端列表与增删改入口
@Composable
fun SimulationListScreen(state: EdgeUiState, viewModel: CaptureViewModel) {
    var showAddDialog by remember { mutableStateOf(false) }
    var editingClient by remember { mutableStateOf<SimulationClientConfig?>(null) }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Box(Modifier.weight(1f)) {
                SectionHeading("模拟客户端", "每个客户端模拟一台手机，自动订阅 Simulator 图像并通过 HTTP 上传")
            }
            Button(
                onClick = { showAddDialog = true },
                shape = RoundedCornerShape(7.dp),
                colors = ButtonDefaults.buttonColors(containerColor = EdgeColors.primary, contentColor = EdgeColors.white),
            ) {
                Icon(Icons.Outlined.Add, null, Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("添加", fontSize = 12.sp)
            }
        }

        if (!state.configError.isNullOrBlank()) {
            Text(state.configError, color = EdgeColors.danger, fontSize = 12.sp, fontWeight = FontWeight.Medium)
        }

        // 展示所有已配置的模拟客户端
        if (state.simulationClients.isEmpty()) {
            Text("尚未配置模拟客户端，点击右上角添加。", color = EdgeColors.muted, fontSize = 12.sp, modifier = Modifier.padding(vertical = 10.dp))
        }
        state.simulationClients.forEach { client ->
            SimulationClientCard(
                client = client,
                onClick = { viewModel.openSimulationDetail(client.config.id) },
                onToggle = { enabled -> viewModel.setSimulationClientEnabled(client.config.id, enabled) },
                onEdit = { editingClient = client.config },
                onDelete = { viewModel.deleteSimulationClient(client.config.id) },
            )
        }

        // 展示模拟采集与转发协议说明
        Card(
            shape = RoundedCornerShape(8.dp),
            colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
            border = BorderStroke(1.dp, EdgeColors.line),
        ) {
            Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text("运行说明", color = EdgeColors.ink, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                Text(
                    "图片下行使用 HTTP Pull，上行使用 HTTP multipart 上传。MQTT 仅用于接收批次通知和上报设备在线状态，不传输图片；未连接 Broker 时按轮询间隔兜底拉取。",
                    color = EdgeColors.muted,
                    fontSize = 11.sp,
                    lineHeight = 16.sp,
                )
            }
        }
    }

    if (showAddDialog) {
        ClientEditDialog(
            initial = null,
            onDismiss = { showAddDialog = false },
            onConfirm = { name, deviceId, cameraId ->
                viewModel.addSimulationClient(name, deviceId, cameraId)
                showAddDialog = false
            },
        )
    }
    editingClient?.let { client ->
        ClientEditDialog(
            initial = client,
            onDismiss = { editingClient = null },
            onConfirm = { name, deviceId, cameraId ->
                viewModel.updateSimulationClient(client.id, name, deviceId, cameraId)
                editingClient = null
            },
        )
    }
}

// 展示单个模拟客户端配置与运行状态
@Composable
private fun SimulationClientCard(
    client: SimulationClientState,
    onClick: () -> Unit,
    onToggle: (Boolean) -> Unit,
    onEdit: () -> Unit,
    onDelete: () -> Unit,
) {
    Card(
        modifier = Modifier.fillMaxWidth().clickable(onClick = onClick),
        shape = RoundedCornerShape(8.dp),
        colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
        border = BorderStroke(1.dp, EdgeColors.line),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            SmallImage(client.subscribedHistory.firstOrNull(), Modifier.size(54.dp))
            Column(Modifier.weight(1f)) {
                Text(client.config.name, color = EdgeColors.ink, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(2.dp))
                Text("${client.config.deviceId} · ${client.config.cameraId}", color = EdgeColors.muted, fontSize = 11.sp)
                Spacer(Modifier.height(3.dp))
                Text(
                    client.statusText,
                    color = if (client.lastError != null) EdgeColors.danger else EdgeColors.muted,
                    fontSize = 11.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    "MQTT ${if (client.mqttConnected) "已连接" else "未连接"} · 订阅 ${client.subscribedCount} · 上传 ${client.uploadedCount}",
                    color = EdgeColors.muted,
                    fontSize = 11.sp,
                )
            }
            Column(horizontalAlignment = Alignment.End) {
                Switch(
                    checked = client.config.enabled,
                    onCheckedChange = onToggle,
                    colors = SwitchDefaults.colors(
                        checkedThumbColor = EdgeColors.white,
                        checkedTrackColor = EdgeColors.primary,
                        uncheckedThumbColor = EdgeColors.white,
                        uncheckedTrackColor = EdgeColors.idle,
                        uncheckedBorderColor = EdgeColors.idle,
                    ),
                )
                Row {
                    IconButton(onClick = onEdit, modifier = Modifier.size(32.dp)) {
                        Icon(Icons.Outlined.Edit, "编辑", Modifier.size(17.dp), tint = EdgeColors.muted)
                    }
                    IconButton(onClick = onDelete, modifier = Modifier.size(32.dp)) {
                        Icon(Icons.Outlined.Delete, "删除", Modifier.size(17.dp), tint = EdgeColors.danger)
                    }
                }
            }
        }
    }
}

// 展示新增或编辑模拟客户端的对话框
@Composable
private fun ClientEditDialog(initial: SimulationClientConfig?, onDismiss: () -> Unit, onConfirm: (String, String, String) -> Unit) {
    var name by remember(initial?.id) { mutableStateOf(initial?.name ?: "") }
    var deviceId by remember(initial?.id) { mutableStateOf(initial?.deviceId ?: "") }
    var cameraId by remember(initial?.id) { mutableStateOf(initial?.cameraId ?: "") }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = EdgeColors.white,
        title = {
            Text(
                if (initial == null) "添加模拟客户端" else "编辑模拟客户端",
                color = EdgeColors.ink,
                fontSize = 16.sp,
                fontWeight = FontWeight.SemiBold,
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                SettingField("名称", name, "例如 模拟相机 1", onValueChange = { name = it })
                SettingField("设备 ID", deviceId, "例如 EDGE_002", onValueChange = { deviceId = it })
                SettingField("摄像头 ID", cameraId, "例如 CAM_002", onValueChange = { cameraId = it })
                Text(
                    "设备 ID 需要与 Simulator 映射一致，例如 EDGE_002 对应 CAM_002。",
                    color = EdgeColors.muted,
                    fontSize = 11.sp,
                    lineHeight = 15.sp,
                )
            }
        },
        confirmButton = {
            Button(
                onClick = { onConfirm(name, deviceId, cameraId) },
                colors = ButtonDefaults.buttonColors(containerColor = EdgeColors.primary, contentColor = EdgeColors.white),
            ) {
                Text("保存", fontSize = 12.sp)
            }
        },
        dismissButton = {
            TextButton(
                onClick = onDismiss,
                colors = ButtonDefaults.textButtonColors(contentColor = EdgeColors.primary),
            ) {
                Text("取消", fontSize = 12.sp)
            }
        },
    )
}
