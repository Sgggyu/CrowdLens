package com.crowdlens.edge.ui.camera

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.ImageCapture
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CameraAlt
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.crowdlens.edge.ui.CaptureViewModel
import com.crowdlens.edge.ui.EdgeUiState
import com.crowdlens.edge.ui.common.EdgeColors
import com.crowdlens.edge.ui.common.ImagePreviewCard
import com.crowdlens.edge.ui.common.SectionHeading
import com.crowdlens.edge.ui.common.StatusCard
import com.crowdlens.edge.ui.common.ThumbnailMatrix
import com.crowdlens.edge.ui.common.ToggleRow
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

// 展示相机预览、自动拍照控制与最近图片队列
@Composable
fun CameraScreen(state: EdgeUiState, viewModel: CaptureViewModel) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val scrollState = rememberScrollState()
    val captureMutex = remember { Mutex() }
    var hasPermission by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    var imageCapture by remember { mutableStateOf<ImageCapture?>(null) }
    var isManualCaptureRunning by remember { mutableStateOf(false) }
    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted -> hasPermission = granted }
    val camera = state.camera
    val settings = state.settings
    val isDetailVisible = camera.isDetailVisible

    // 详情页按返回键关闭
    BackHandler(enabled = isDetailVisible) { viewModel.closeCameraDetail() }

    // 自动拍照循环：仅在相机页可见、有权限且预览已就绪时运行，详情页切换不重启
    LaunchedEffect(camera.autoCaptureEnabled, hasPermission, imageCapture, settings.cameraIntervalSeconds) {
        val capture = imageCapture
        if (!camera.autoCaptureEnabled || !hasPermission || capture == null) return@LaunchedEffect
        while (isActive) {
            viewModel.retryPendingCameraUpload()
            try {
                val path = captureMutex.withLock { takeCameraPhoto(context, context.cacheDir, capture) }
                viewModel.acceptCameraImage(path)
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                viewModel.setCameraError(error.message ?: "拍照失败")
            }
            delay(settings.cameraIntervalSeconds.coerceAtLeast(1).toLong() * 1000L)
        }
    }

    // 手动快门：相机就绪且无手动任务时触发一次拍摄
    val requestManualCapture: () -> Unit = {
        val capture = imageCapture
        if (!isManualCaptureRunning && capture != null) {
            isManualCaptureRunning = true
            scope.launch {
                try {
                    val path = captureMutex.withLock { takeCameraPhoto(context, context.cacheDir, capture) }
                    viewModel.acceptCameraImage(path)
                } catch (error: CancellationException) {
                    throw error
                } catch (error: Exception) {
                    viewModel.setCameraError(error.message ?: "拍照失败")
                } finally {
                    isManualCaptureRunning = false
                }
            }
        }
    }

    Box(Modifier.fillMaxSize()) {
        Column(
            modifier = if (isDetailVisible) {
                Modifier.fillMaxSize()
            } else {
                Modifier.fillMaxSize().verticalScroll(scrollState).padding(horizontal = 16.dp, vertical = 14.dp)
            },
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (!isDetailVisible) {
                SectionHeading("相机实拍", "按配置间隔自动拍照并通过 HTTP 上传，MQTT 仅上报设备状态")
            }

            // 展示相机预览或权限引导，详情页复用同一预览铺满全屏
            Card(
                modifier = if (isDetailVisible) Modifier.fillMaxSize() else Modifier.fillMaxWidth(),
                shape = if (isDetailVisible) RoundedCornerShape(0.dp) else RoundedCornerShape(8.dp),
                colors = CardDefaults.cardColors(
                    containerColor = if (isDetailVisible && hasPermission) Color.Black else EdgeColors.white,
                ),
                border = if (isDetailVisible) null else BorderStroke(1.dp, EdgeColors.line),
            ) {
                Box(
                    modifier = Modifier
                        .then(
                            if (isDetailVisible) {
                                Modifier.fillMaxSize()
                            } else {
                                Modifier.fillMaxWidth().height(235.dp).background(EdgeColors.idleSoft).clickable { viewModel.openCameraDetail() }
                            },
                        ),
                    contentAlignment = Alignment.Center,
                ) {
                    if (hasPermission) {
                        CameraPreview(Modifier.fillMaxSize()) { imageCapture = it }
                    } else {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Icon(Icons.Outlined.CameraAlt, null, Modifier.size(32.dp), tint = EdgeColors.muted)
                            Spacer(Modifier.height(8.dp))
                            Text("授予相机权限后才能预览和拍摄", color = EdgeColors.muted, fontSize = 12.sp)
                            Spacer(Modifier.height(10.dp))
                            Button(
                                onClick = { permissionLauncher.launch(Manifest.permission.CAMERA) },
                                shape = RoundedCornerShape(7.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = EdgeColors.primary, contentColor = EdgeColors.white),
                            ) {
                                Text("授予相机权限", fontSize = 12.sp)
                            }
                        }
                    }
                }
            }

            if (!isDetailVisible) {
                // 展示自动拍照开关、拍摄间隔与手动拍照入口
                Card(
                    shape = RoundedCornerShape(8.dp),
                    colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
                    border = BorderStroke(1.dp, EdgeColors.line),
                ) {
                    Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        ToggleRow(
                            label = "自动拍照",
                            description = "每 ${settings.cameraIntervalSeconds} 秒拍摄并上传 · ${settings.cameraDeviceId} / ${settings.cameraId}",
                            checked = camera.autoCaptureEnabled,
                            onCheckedChange = viewModel::setCameraAutoCapture,
                            enabled = hasPermission,
                        )
                        if (!hasPermission) {
                            Text("需要先授予相机权限才能开启自动拍照。", color = EdgeColors.warning, fontSize = 11.sp)
                        }
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                onClick = requestManualCapture,
                                enabled = hasPermission && imageCapture != null && !camera.autoCaptureEnabled && !isManualCaptureRunning,
                                modifier = Modifier.weight(1f).height(42.dp),
                                shape = RoundedCornerShape(7.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = EdgeColors.primary,
                                    contentColor = EdgeColors.white,
                                    disabledContainerColor = EdgeColors.idleSoft,
                                    disabledContentColor = EdgeColors.muted,
                                ),
                            ) {
                                Icon(Icons.Outlined.CameraAlt, null, Modifier.size(16.dp))
                                Spacer(Modifier.width(6.dp))
                                Text(if (camera.autoCaptureEnabled) "自动拍摄中" else "手动拍照", fontSize = 12.sp)
                            }
                            if (camera.pendingUpload != null && settings.autoUploadCamera) {
                                OutlinedButton(
                                    onClick = viewModel::retryPendingCameraUpload,
                                    modifier = Modifier.height(42.dp),
                                    shape = RoundedCornerShape(7.dp),
                                    border = BorderStroke(1.dp, EdgeColors.primary),
                                    colors = ButtonDefaults.outlinedButtonColors(contentColor = EdgeColors.primary),
                                ) {
                                    Text("重试上传", fontSize = 12.sp)
                                }
                            }
                        }
                    }
                }

                // 展示相机运行状态与传输统计
                StatusCard(
                    statusText = camera.statusText,
                    detailText = "HTTP 自动上传 ${if (settings.autoUploadCamera) "已开启" else "已关闭"} · MQTT ${if (camera.mqttConnected) "已连接" else "未连接"} · 累计拍摄 ${camera.capturedCount} · 累计上传 ${camera.uploadedCount}",
                    errorText = camera.lastError,
                )

                // 展示最新拍摄图像与最近三张拍摄缩略图
                val latestCaptured = camera.capturedHistory.firstOrNull()
                ImagePreviewCard(
                    image = latestCaptured,
                    title = latestCaptured?.let { "最新拍摄 · ${it.batchId}" } ?: "最新拍摄",
                    subtitle = latestCaptured?.let { "${it.width} × ${it.height} · ${it.sizeBytes} B · ${it.capturedAt}" } ?: "尚无拍摄记录",
                )
                ThumbnailMatrix("最近拍摄", camera.capturedHistory, "暂无拍摄图片")

                // 展示最新上传图像与最近三张上传缩略图
                val latestUploaded = camera.uploadedHistory.firstOrNull()
                ImagePreviewCard(
                    image = latestUploaded?.image,
                    title = latestUploaded?.let { "最新上传 · ${it.image.batchId}" } ?: "最新上传",
                    subtitle = latestUploaded?.let { "HTTP ${it.durationMs} ms · 接收端 ${it.serverReceivedAt}" } ?: "尚无上传记录",
                )
                ThumbnailMatrix("最近上传", camera.uploadedHistory.map { it.image }, "暂无上传图片")
            }
        }

        if (isDetailVisible) {
            CameraDetailOverlay(
                hasPermission = hasPermission,
                canCapture = hasPermission && imageCapture != null,
                isManualCaptureRunning = isManualCaptureRunning,
                autoCaptureEnabled = camera.autoCaptureEnabled,
                lastUploadedImage = camera.uploadedHistory.firstOrNull()?.image,
                onBack = viewModel::closeCameraDetail,
                onAutoCaptureChange = viewModel::setCameraAutoCapture,
                onManualCapture = requestManualCapture,
            )
        }
    }
}
