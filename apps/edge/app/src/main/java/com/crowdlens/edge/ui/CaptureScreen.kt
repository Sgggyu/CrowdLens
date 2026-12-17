package com.crowdlens.edge.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CameraAlt
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.crowdlens.edge.ui.camera.CameraScreen
import com.crowdlens.edge.ui.common.EdgeColors
import com.crowdlens.edge.ui.common.StatusPill
import com.crowdlens.edge.ui.config.ConfigScreen
import com.crowdlens.edge.ui.simulation.SimulationDetailScreen
import com.crowdlens.edge.ui.simulation.SimulationListScreen

// 展示 Edge 应用主框架与页面导航
@Composable
fun CaptureScreen(viewModel: CaptureViewModel) {
    val state by viewModel.state.collectAsState()
    val isCameraDetail = state.section == AppSection.CAMERA && state.camera.isDetailVisible
    Scaffold(
        containerColor = EdgeColors.canvas,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        topBar = { if (!isCameraDetail) AppHeader(state) },
        bottomBar = { if (!isCameraDetail) AppNavigation(state.section, viewModel::selectSection) },
    ) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) {
            if (state.section == AppSection.CAMERA) {
                CameraScreen(state, viewModel)
            } else {
                // 模拟与配置页保持统一滚动内容布局
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .windowInsetsPadding(WindowInsets.navigationBars)
                        .verticalScroll(rememberScrollState())
                        .padding(horizontal = 16.dp, vertical = 14.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    when {
                        state.section == AppSection.SIMULATION && state.selectedSimulationClientId != null -> SimulationDetailScreen(state, viewModel)
                        state.section == AppSection.SIMULATION -> SimulationListScreen(state, viewModel)
                        else -> ConfigScreen(state, viewModel)
                    }
                }
            }
        }
    }
}

// 展示应用名称与模拟运行数量
@Composable
private fun AppHeader(state: EdgeUiState) {
    val runningClients = state.simulationClients.count { it.isRunning }
    Surface(color = EdgeColors.white) {
        Column {
            Row(
                modifier = Modifier.fillMaxWidth().height(60.dp).padding(horizontal = 16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        Modifier.size(32.dp).clip(RoundedCornerShape(7.dp)).background(EdgeColors.primarySoft),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text("C", color = EdgeColors.primary, fontSize = 18.sp, fontWeight = FontWeight.Black)
                    }
                    Spacer(Modifier.width(9.dp))
                    Column {
                        Text("CrowdLens", color = EdgeColors.ink, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                        Text("EDGE · PHASE 01", color = EdgeColors.muted, fontSize = 10.sp)
                    }
                }
                StatusPill("模拟 $runningClients/${state.simulationClients.size}", active = runningClients > 0)
            }
            HorizontalDivider(color = EdgeColors.line)
        }
    }
}

// 提供模拟、相机和配置页面的底部导航
@Composable
private fun AppNavigation(section: AppSection, onSelectSection: (AppSection) -> Unit) {
    NavigationBar(containerColor = EdgeColors.white, tonalElevation = 0.dp, windowInsets = WindowInsets.navigationBars) {
        NavigationBarItem(
            selected = section == AppSection.SIMULATION,
            onClick = { onSelectSection(AppSection.SIMULATION) },
            icon = { Icon(Icons.Outlined.PhotoLibrary, null) },
            label = { Text("模拟", fontSize = 11.sp) },
            colors = NavigationBarItemDefaults.colors(
                selectedIconColor = EdgeColors.primary,
                selectedTextColor = EdgeColors.primary,
                indicatorColor = EdgeColors.primarySoft,
                unselectedIconColor = EdgeColors.muted,
                unselectedTextColor = EdgeColors.muted,
            ),
        )
        NavigationBarItem(
            selected = section == AppSection.CAMERA,
            onClick = { onSelectSection(AppSection.CAMERA) },
            icon = { Icon(Icons.Outlined.CameraAlt, null) },
            label = { Text("相机", fontSize = 11.sp) },
            colors = NavigationBarItemDefaults.colors(
                selectedIconColor = EdgeColors.primary,
                selectedTextColor = EdgeColors.primary,
                indicatorColor = EdgeColors.primarySoft,
                unselectedIconColor = EdgeColors.muted,
                unselectedTextColor = EdgeColors.muted,
            ),
        )
        NavigationBarItem(
            selected = section == AppSection.CONFIG,
            onClick = { onSelectSection(AppSection.CONFIG) },
            icon = { Icon(Icons.Outlined.Settings, null) },
            label = { Text("配置", fontSize = 11.sp) },
            colors = NavigationBarItemDefaults.colors(
                selectedIconColor = EdgeColors.primary,
                selectedTextColor = EdgeColors.primary,
                indicatorColor = EdgeColors.primarySoft,
                unselectedIconColor = EdgeColors.muted,
                unselectedTextColor = EdgeColors.muted,
            ),
        )
    }
}
