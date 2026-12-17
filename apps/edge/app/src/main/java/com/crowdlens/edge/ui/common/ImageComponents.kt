package com.crowdlens.edge.ui.common

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.crowdlens.edge.data.model.CaptureImage
import java.io.File

// 展示当前图像及其标题信息
@Composable
fun ImagePreviewCard(image: CaptureImage?, title: String, subtitle: String) {
    Card(
        shape = RoundedCornerShape(8.dp),
        colors = CardDefaults.cardColors(containerColor = EdgeColors.white),
        border = BorderStroke(1.dp, EdgeColors.line),
    ) {
        Column {
            Box(Modifier.fillMaxWidth().aspectRatio(1.6f).background(EdgeColors.idleSoft), contentAlignment = Alignment.Center) {
                val bitmap = rememberBitmap(image?.filePath, 1280)
                if (bitmap != null) {
                    Image(bitmap, contentDescription = title, modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Fit)
                } else {
                    Text("暂无图片", color = EdgeColors.muted, fontSize = 12.sp)
                }
            }
            Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 9.dp)) {
                Text(title, color = EdgeColors.ink, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(3.dp))
                Text(subtitle, color = EdgeColors.muted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

// 以三列缩略图矩阵展示最近缓存图像
@Composable
fun ThumbnailMatrix(title: String, images: List<CaptureImage>, emptyText: String, modifier: Modifier = Modifier) {
    Column(modifier, verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = androidx.compose.foundation.layout.Arrangement.SpaceBetween) {
            Text(title, color = EdgeColors.ink, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            Text("最近 3 张", color = EdgeColors.muted, fontSize = 11.sp)
        }
        if (images.isEmpty()) {
            Text(emptyText, color = EdgeColors.muted, fontSize = 12.sp, modifier = Modifier.padding(vertical = 8.dp))
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
            repeat(3) { index ->
                val image = images.getOrNull(index)
                Box(
                    Modifier.weight(1f).aspectRatio(1.5f).clip(RoundedCornerShape(6.dp)).background(EdgeColors.idleSoft),
                    contentAlignment = Alignment.Center,
                ) {
                    val bitmap = rememberBitmap(image?.thumbnailPath, 320)
                    if (bitmap != null) {
                        Image(bitmap, contentDescription = "缓存图片 ${index + 1}", modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                    } else {
                        Text("—", color = EdgeColors.muted, fontSize = 12.sp)
                    }
                }
            }
        }
    }
}

// 展示列表项使用的小缩略图
@Composable
fun SmallImage(image: CaptureImage?, modifier: Modifier = Modifier) {
    Box(modifier.clip(RoundedCornerShape(6.dp)).background(EdgeColors.idleSoft), contentAlignment = Alignment.Center) {
        val bitmap = rememberBitmap(image?.thumbnailPath, 160)
        if (bitmap != null) {
            Image(bitmap, contentDescription = "最近图像", modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        } else {
            Text("无图", color = EdgeColors.muted, fontSize = 10.sp)
        }
    }
}

// 按路径读取并缓存界面使用的位图
@Composable
fun rememberBitmap(path: String?, maxSize: Int): ImageBitmap? {
    return remember(path, maxSize) {
        if (path.isNullOrBlank()) null else decodeScaledBitmap(path, maxSize)
    }
}

// 按最大边长采样解码缓存图像
private fun decodeScaledBitmap(path: String, maxSize: Int): ImageBitmap? {
    val file = File(path)
    if (!file.isFile) return null
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeFile(path, bounds)
    if (bounds.outWidth < 1 || bounds.outHeight < 1) return null
    var sampleSize = 1
    while (bounds.outWidth / sampleSize > maxSize || bounds.outHeight / sampleSize > maxSize) {
        sampleSize *= 2
    }
    val options = BitmapFactory.Options().apply { inSampleSize = sampleSize }
    val bitmap = BitmapFactory.decodeFile(path, options) ?: return null
    return applyExifOrientation(path, bitmap).asImageBitmap()
}

// 按 EXIF 方向旋转解码后的位图
private fun applyExifOrientation(path: String, bitmap: Bitmap): Bitmap {
    val orientation = runCatching {
        ExifInterface(path).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
    }.getOrDefault(ExifInterface.ORIENTATION_NORMAL)
    val matrix = Matrix()
    when (orientation) {
        ExifInterface.ORIENTATION_ROTATE_90 -> matrix.postRotate(90f)
        ExifInterface.ORIENTATION_ROTATE_180 -> matrix.postRotate(180f)
        ExifInterface.ORIENTATION_ROTATE_270 -> matrix.postRotate(270f)
        ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> matrix.postScale(-1f, 1f)
        ExifInterface.ORIENTATION_FLIP_VERTICAL -> matrix.postScale(1f, -1f)
        ExifInterface.ORIENTATION_TRANSPOSE -> {
            matrix.postRotate(90f)
            matrix.postScale(-1f, 1f)
        }
        ExifInterface.ORIENTATION_TRANSVERSE -> {
            matrix.postRotate(270f)
            matrix.postScale(-1f, 1f)
        }
        else -> return bitmap
    }
    val rotated = Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    if (rotated !== bitmap) bitmap.recycle()
    return rotated
}
