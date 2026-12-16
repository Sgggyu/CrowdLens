package com.crowdlens.edge.ui.common

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// 管理 Edge 界面的高对比度色板
object EdgeColors {
    val ink = Color(0xFF17212B)
    val muted = Color(0xFF4A5A64)
    val primary = Color(0xFF0B6B4B)
    val primarySoft = Color(0xFFDDF2E8)
    val canvas = Color(0xFFF4F6F8)
    val line = Color(0xFFD5DEE4)
    val white = Color(0xFFFFFFFF)
    val danger = Color(0xFFB3261E)
    val dangerSoft = Color(0xFFFCE9E7)
    val warning = Color(0xFF8A5A00)
    val warningSoft = Color(0xFFFFF4D6)
    val idle = Color(0xFF5B6B75)
    val idleSoft = Color(0xFFE8ECEF)
    val outline = Color(0xFF6B7B85)
}

// 提供 Edge 统一的高对比度浅色主题
@Composable
fun CrowdLensTheme(content: @Composable () -> Unit) {
    val colorScheme = lightColorScheme(
        primary = EdgeColors.primary,
        onPrimary = EdgeColors.white,
        primaryContainer = EdgeColors.primarySoft,
        onPrimaryContainer = EdgeColors.ink,
        secondary = EdgeColors.muted,
        onSecondary = EdgeColors.white,
        background = EdgeColors.canvas,
        onBackground = EdgeColors.ink,
        surface = EdgeColors.white,
        onSurface = EdgeColors.ink,
        surfaceVariant = EdgeColors.canvas,
        onSurfaceVariant = EdgeColors.muted,
        outline = EdgeColors.outline,
        error = EdgeColors.danger,
        onError = EdgeColors.white,
        errorContainer = EdgeColors.dangerSoft,
        onErrorContainer = EdgeColors.danger,
    )
    MaterialTheme(colorScheme = colorScheme, content = content)
}
