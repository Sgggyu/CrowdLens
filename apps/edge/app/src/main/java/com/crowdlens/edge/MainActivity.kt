package com.crowdlens.edge

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.viewmodel.compose.viewModel
import com.crowdlens.edge.ui.CaptureScreen
import com.crowdlens.edge.ui.common.CrowdLensTheme

// 承载 Edge 应用的 Compose 主界面
class MainActivity : ComponentActivity() {
    // 初始化系统栏布局并挂载采集页面
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            CrowdLensTheme {
                CaptureScreen(viewModel())
            }
        }
    }
}
