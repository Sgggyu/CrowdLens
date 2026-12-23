# CrowdLens Fusion Engine

CrowdLens Fusion Engine 是独立的 N 视角地面坐标融合与密度分析 Python 包。它接收场景、相机标定和检测框，完成脚点投影、跨视角去重、归一化高斯密度网格、覆盖掩码和区域统计，不依赖 Server、数据库、消息队列、模型权重或数据集目录。

## 安装

在 `packages/fusion-engine` 目录执行，安装包及测试依赖。

```bash
# 安装可编辑包和 pytest 测试依赖
python -m pip install -e ".[test]"
```

## 测试

在 `packages/fusion-engine` 目录执行，确认算法包测试全部通过。

```bash
# 运行单元和集成测试
python -m pytest
```

## 合成示例

在 `packages/fusion-engine` 目录执行，运行不依赖外部数据的示例。

```bash
# 打印融合人数和网格积分，并输出可选的 PNG 热力图
python examples/synthetic_scene.py --output /tmp/crowdlens_heatmap.png
```

示例会构造两个相机的简单标定和检测框，打印融合人数、密度网格积分及区域统计。`render_heatmap_png` 使用 OpenCV 直接写 PNG，可选用于查看俯视密度结果。

## 基本调用

```python
from crowdlens_fusion import fuse
from crowdlens_fusion.models import FusionOptions

result = fuse(scene_config, camera_configs, observations, FusionOptions())
payload = result.to_dict()
```

统一约定标定单应矩阵为世界地面米制坐标到图像像素坐标。检测框使用原图像素坐标，脚点取底边中心。图像已去畸变或畸变可忽略，非零畸变参数会在结果元数据中记录警告。
