package com.crowdlens.edge

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.viewmodel.compose.viewModel
import com.crowdlens.edge.ui.CaptureScreen
import com.crowdlens.edge.ui.common.CrowdLensTheme

// 承载 Edge 应用的 Compose 主界面
class MainActivity : ComponentActivity() {
    // 初始化全屏系统栏并挂载采集页面
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        hideSystemBars()
        setContent {
            CrowdLensTheme {
                CaptureScreen(viewModel())
            }
        }
    }

    // 页面恢复可见时保持全屏沉浸
    override fun onResume() {
        super.onResume()
        hideSystemBars()
    }

    // 窗口重新获得焦点时保持全屏沉浸
    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) {
            hideSystemBars()
        }
    }

    // 隐藏系统状态栏和导航栏，边缘滑动时临时显示
    private fun hideSystemBars() {
        WindowCompat.getInsetsController(window, window.decorView).apply {
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            hide(WindowInsetsCompat.Type.systemBars())
        }
    }
}
