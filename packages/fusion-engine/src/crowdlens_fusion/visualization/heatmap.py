"""密度网格 PNG 俯视图渲染。"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from crowdlens_fusion.errors import InvalidInputError
from crowdlens_fusion.models import FusionResult

# 将融合密度网格渲染为 PNG 文件
def render_heatmap_png(
    result: FusionResult,
    output_path: str | Path,
    colormap: str = "viridis",
) -> Path:
    values = np.asarray(result.density_grid.values, dtype=float)
    if values.shape != (result.density_grid.rows, result.density_grid.cols):
        raise InvalidInputError("density grid values shape does not match rows and cols")
    if not np.isfinite(values).all():
        raise InvalidInputError("density grid contains non-finite values")

    # 归一化密度并使用 OpenCV 内置色图
    maximum = float(values.max()) if values.size else 0.0
    if maximum > 0:
        normalized = np.clip(values / maximum * 255.0, 0, 255).astype(np.uint8)
    else:
        normalized = np.zeros(values.shape, dtype=np.uint8)
    colormap_name = colormap.lower()
    colormap_value = {
        "viridis": getattr(cv2, "COLORMAP_VIRIDIS", cv2.COLORMAP_JET),
        "jet": cv2.COLORMAP_JET,
        "turbo": getattr(cv2, "COLORMAP_TURBO", cv2.COLORMAP_JET),
        "hot": cv2.COLORMAP_HOT,
    }.get(colormap_name)
    if colormap_value is None:
        raise InvalidInputError(f"unsupported colormap: {colormap}")
    image = cv2.applyColorMap(normalized, colormap_value)

    # 在俯视网格上叠加融合人员位置
    for position in result.fused_positions:
        column = int((position.x_m - result.density_grid.origin_x_m) / result.density_grid.cell_size_m)
        row = int((position.y_m - result.density_grid.origin_y_m) / result.density_grid.cell_size_m)
        if 0 <= column < result.density_grid.cols and 0 <= row < result.density_grid.rows:
            cv2.circle(image, (column, row), 2, (255, 255, 255), -1)

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), image):
        raise InvalidInputError(f"failed to write heatmap: {path}")
    return path
