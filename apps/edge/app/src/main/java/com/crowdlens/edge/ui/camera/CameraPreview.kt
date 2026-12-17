package com.crowdlens.edge.ui.camera

import android.content.Context
import android.hardware.display.DisplayManager
import android.os.Handler
import android.os.Looper
import android.view.Display
import android.view.Surface
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import java.io.File
import java.util.UUID
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.suspendCancellableCoroutine

// 绑定 CameraX 预览并返回拍照控制器
@Composable
fun CameraPreview(modifier: Modifier = Modifier, onReady: (ImageCapture?) -> Unit) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val previewView = remember { PreviewView(context).apply { scaleType = PreviewView.ScaleType.FILL_CENTER } }
    val providerFuture = remember { ProcessCameraProvider.getInstance(context) }
    var provider by remember { mutableStateOf<ProcessCameraProvider?>(null) }

    AndroidView(factory = { previewView }, modifier = modifier.clip(RoundedCornerShape(0.dp)))
    DisposableEffect(lifecycleOwner, previewView) {
        var boundCapture: ImageCapture? = null

        // 按预览视图当前显示方向更新拍照输出旋转
        val updateCaptureRotation = {
            val rotation = previewView.display?.rotation ?: Surface.ROTATION_0
            boundCapture?.targetRotation = rotation
        }

        val displayListener = object : DisplayManager.DisplayListener {
            override fun onDisplayAdded(displayId: Int) = Unit
            override fun onDisplayRemoved(displayId: Int) = Unit
            override fun onDisplayChanged(displayId: Int) {
                previewView.post { updateCaptureRotation() }
            }
        }
        val displayManager = context.getSystemService(DisplayManager::class.java)
        displayManager?.registerDisplayListener(displayListener, Handler(Looper.getMainLooper()))

        val listener = Runnable {
            try {
                provider = providerFuture.get()
                val preview = Preview.Builder().build().also { it.surfaceProvider = previewView.surfaceProvider }
                val rotation = previewView.display?.rotation ?: Surface.ROTATION_0
                val capture = ImageCapture.Builder().setTargetRotation(rotation).build()
                boundCapture = capture
                provider?.unbindAll()
                provider?.bindToLifecycle(lifecycleOwner, CameraSelector.DEFAULT_BACK_CAMERA, preview, capture)
                previewView.post { updateCaptureRotation() }
                onReady(capture)
            } catch (_: Exception) {
                onReady(null)
            }
        }
        providerFuture.addListener(listener, ContextCompat.getMainExecutor(context))
        onDispose {
            displayManager?.unregisterDisplayListener(displayListener)
            provider?.unbindAll()
            boundCapture = null
            onReady(null)
        }
    }
}

// 异步拍摄一张 JPEG 并返回文件路径
suspend fun takeCameraPhoto(context: Context, cacheDir: File, imageCapture: ImageCapture): String =
    suspendCancellableCoroutine { continuation ->
        // 拍照前按当前屏幕方向校正输出旋转，避免旋转监听延迟导致照片方向错误
        context.getSystemService(DisplayManager::class.java)?.getDisplay(Display.DEFAULT_DISPLAY)?.let { display ->
            imageCapture.targetRotation = display.rotation
        }

        val file = File(cacheDir, "photo-${UUID.randomUUID()}.jpg")
        val options = ImageCapture.OutputFileOptions.Builder(file).build()
        imageCapture.takePicture(options, ContextCompat.getMainExecutor(context), object : ImageCapture.OnImageSavedCallback {
            override fun onImageSaved(outputFileResults: ImageCapture.OutputFileResults) {
                if (continuation.isActive) continuation.resume(file.absolutePath)
            }

            override fun onError(exception: ImageCaptureException) {
                file.delete()
                if (continuation.isActive) continuation.resumeWithException(IllegalStateException(exception.message ?: "拍照失败"))
            }
        })
    }
