"""检测输入图像读取与基础校验。"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from crowdlens_detection.errors import InvalidImageError

ImageInput = str | Path | np.ndarray


# 校验图像数组为 H×W×3 的 uint8 BGR 图像
def validate_image_array(image: np.ndarray, source: str) -> np.ndarray:
    if not isinstance(image, np.ndarray):
        raise InvalidImageError(f"图像必须为 numpy 数组: {source}")
    if image.ndim != 3 or image.shape[2] != 3:
        raise InvalidImageError(
            f"图像必须为 H×W×3 三通道数组 ({source})，实际 shape={image.shape}"
        )
    if image.shape[0] == 0 or image.shape[1] == 0:
        raise InvalidImageError(f"图像宽高不能为空 ({source})")
    if image.dtype != np.uint8:
        raise InvalidImageError(
            f"图像数组 dtype 必须为 uint8 ({source})，实际 dtype={image.dtype}"
        )
    return image


# 从文件路径或 BGR 数组读取并校验原图
def load_image_array(image: ImageInput) -> np.ndarray:
    # 文件输入通过 OpenCV 解码为 BGR uint8 原图尺寸数组
    if isinstance(image, (str, Path)):
        image_path = Path(image)
        if not image_path.is_file():
            raise InvalidImageError(f"图像文件不存在: {image_path}")
        try:
            encoded = np.fromfile(str(image_path), dtype=np.uint8)
        except OSError as error:
            raise InvalidImageError(f"无法读取图像文件: {image_path}") from error
        if encoded.size == 0:
            raise InvalidImageError(f"图像文件为空: {image_path}")
        decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        if decoded is None:
            raise InvalidImageError(f"无法解码图像文件: {image_path}")
        return validate_image_array(decoded, str(image_path))

    # 数组输入按 OpenCV 约定使用 BGR uint8，不修改原始尺寸
    if isinstance(image, np.ndarray):
        return validate_image_array(image, "numpy array")

    raise InvalidImageError(f"不支持的图像输入类型: {type(image).__name__}")
