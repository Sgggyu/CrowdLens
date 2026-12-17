package com.crowdlens.edge.data.storage

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import com.crowdlens.edge.data.model.CaptureImage
import com.crowdlens.edge.data.model.CaptureImageFile
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.MessageDigest
import java.util.UUID

// 管理采集图像缓存文件、尺寸解析与缩略图
class ImageFileManager(context: Context) {
    private val cacheDir = context.applicationContext.cacheDir

    // 保存 Simulator 下发的 JPEG 并生成图像文件信息
    fun createSimulationImageFile(bytes: ByteArray): CaptureImageFile {
        val file = File(cacheDir, "simulation-${UUID.randomUUID()}.jpg")
        file.writeBytes(bytes)
        return createCaptureImageFile(file, bytes)
    }

    // 读取 CameraX 保存的 JPEG 并生成图像文件信息
    fun createCameraImageFile(filePath: String): CaptureImageFile {
        val file = File(filePath)
        if (!file.isFile) throw IllegalStateException("照片文件不存在")
        return createCaptureImageFile(file, file.readBytes())
    }

    // 解析 JPEG 尺寸与哈希并生成缩略图
    private fun createCaptureImageFile(file: File, bytes: ByteArray): CaptureImageFile {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        if (bounds.outWidth < 1 || bounds.outHeight < 1) {
            file.delete()
            throw IllegalStateException("图像无法解码")
        }

        // 生成界面展示使用的轻量缩略图并计算图像校验值
        val thumbnailFile = File(cacheDir, "thumb-${file.name}")
        createThumbnail(file, thumbnailFile)
        val sha256 = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        return CaptureImageFile(file.absolutePath, thumbnailFile.absolutePath, bounds.outWidth, bounds.outHeight, bytes.size, sha256)
    }

    // 按最大边长生成轻量缩略图文件
    private fun createThumbnail(sourceFile: File, targetFile: File) {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(sourceFile.absolutePath, bounds)
        var sampleSize = 1
        while (bounds.outWidth / sampleSize > 320 || bounds.outHeight / sampleSize > 180) {
            sampleSize *= 2
        }
        val options = BitmapFactory.Options().apply { inSampleSize = sampleSize }
        val decoded = BitmapFactory.decodeFile(sourceFile.absolutePath, options) ?: return
        val bitmap = applyExifOrientation(sourceFile.absolutePath, decoded)
        val scale = minOf(1f, 320f / bitmap.width, 180f / bitmap.height)
        val width = (bitmap.width * scale).toInt().coerceAtLeast(1)
        val height = (bitmap.height * scale).toInt().coerceAtLeast(1)
        val resized = if (width == bitmap.width && height == bitmap.height) bitmap else Bitmap.createScaledBitmap(bitmap, width, height, true)
        val output = ByteArrayOutputStream()
        resized.compress(Bitmap.CompressFormat.JPEG, 75, output)
        targetFile.writeBytes(output.toByteArray())
        if (resized !== bitmap) resized.recycle()
        bitmap.recycle()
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

    // 删除不再被界面引用的缓存图像
    fun deleteImageFile(image: CaptureImage) {
        runCatching { File(image.filePath).delete() }
        runCatching { File(image.thumbnailPath).delete() }
    }
}
