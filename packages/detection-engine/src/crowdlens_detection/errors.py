"""检测引擎错误类型。"""

from __future__ import annotations


# 表示输入图像无法读取或格式非法
class InvalidImageError(ValueError):
    pass


# 表示模型权重或推理依赖无法加载
class ModelLoadError(RuntimeError):
    pass
