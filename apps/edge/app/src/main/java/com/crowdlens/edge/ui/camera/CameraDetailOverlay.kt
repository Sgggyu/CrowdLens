package com.crowdlens.edge.ui.camera

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.CameraAlt
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.ui.common.EdgeColors
import com.crowdlens.edge.ui.common.rememberBitmap

// 展示相机详情页的返回入口与底部拍摄控制
@Composable
fun CameraDetailOverlay(
    hasPermission: Boolean,
    canCapture: Boolean,
    isManualCaptureRunning: Boolean,
    autoCaptureEnabled: Boolean,
    lastUploadedImage: CaptureImage?,
    onBack: () -> Unit,
    onAutoCaptureChange: (Boolean) -> Unit,
    onManualCapture: () -> Unit,
) {
    Box(Modifier.fillMaxSize()) {
        // 顶部返回按钮并避开屏幕安全区域
        Surface(
            modifier = Modifier
                .align(Alignment.TopStart)
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .padding(12.dp),
            shape = CircleShape,
            color = EdgeColors.white.copy(alpha = 0.92f),
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "返回", tint = EdgeColors.ink)
            }
        }

        // 底部控制条：左侧自动拍照开关、中间快门、右侧最近上传缩略图
        Box(
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .padding(horizontal = 20.dp, vertical = 16.dp),
        ) {
            // 自动拍照开关与预览页共用同一状态
            Surface(
                modifier = Modifier.align(Alignment.CenterStart),
                shape = RoundedCornerShape(12.dp),
                color = EdgeColors.white.copy(alpha = 0.92f),
            ) {
                Column(
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Switch(
                        checked = autoCaptureEnabled,
                        onCheckedChange = onAutoCaptureChange,
                        enabled = hasPermission,
                        colors = SwitchDefaults.colors(
                            checkedThumbColor = EdgeColors.white,
                            checkedTrackColor = EdgeColors.primary,
                            uncheckedThumbColor = EdgeColors.white,
                            uncheckedTrackColor = EdgeColors.idle,
                            uncheckedBorderColor = EdgeColors.idle,
                            disabledCheckedThumbColor = EdgeColors.white,
                            disabledCheckedTrackColor = EdgeColors.outline,
                            disabledUncheckedThumbColor = EdgeColors.white,
                            disabledUncheckedTrackColor = EdgeColors.idleSoft,
                        ),
                    )
                    Text("自动拍照", color = EdgeColors.ink, fontSize = 11.sp, fontWeight = FontWeight.Medium)
                }
            }

            // 手动拍照快门，复用拍照上传流程并防止重入
            Button(
                onClick = onManualCapture,
                enabled = canCapture && !isManualCaptureRunning,
                modifier = Modifier.align(Alignment.Center).size(68.dp),
                shape = CircleShape,
                contentPadding = PaddingValues(0.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = EdgeColors.primary,
                    contentColor = EdgeColors.white,
                    disabledContainerColor = EdgeColors.idleSoft,
                    disabledContentColor = EdgeColors.muted,
                ),
            ) {
                Icon(Icons.Outlined.CameraAlt, contentDescription = "拍照", modifier = Modifier.size(28.dp))
            }

            // 最近一次上传图像缩略图，仅用于展示
            Box(
                modifier = Modifier
                    .align(Alignment.CenterEnd)
                    .size(56.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(EdgeColors.idleSoft),
                contentAlignment = Alignment.Center,
            ) {
                val bitmap = rememberBitmap(lastUploadedImage?.thumbnailPath, 160)
                if (bitmap != null) {
                    Image(bitmap, contentDescription = "最近上传", modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                } else {
                    Text("暂无上传", color = EdgeColors.muted, fontSize = 10.sp)
                }
            }
        }
    }
}
