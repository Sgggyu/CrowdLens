# CrowdLens Detection Engine

CrowdLens Detection Engine 是独立的人员检测算法包：输入一张图片，输出原图像素坐标下的人体检测框、置信度、人数、模型版本与推理配置摘要。模型使用 YOLOv8n COCO 预训练权重，只检测 `person` 类（类 ID 0），输出的是人体框而不是人头框。

当前范围与限制：

- 只做单张图片/批量图片的单图检测，不包含多视角融合、密度估计与告警；
- 算法包不依赖 FastAPI、SQLite、MinIO、Redis、Android 或 MQTT，可脱离 Server 单独运行；
- 权重文件不随仓库提交，需要本地下载；默认使用 CPU 推理（本机未验证 GPU 路径）；
- Ultralytics 包与权重遵循 AGPL-3.0，分发或网络服务衍生代码需遵守其开源要求。

## 首次准备（只做一次）

以下命令从仓库根目录开始，要求 Python 3.11+（本机实测 3.12.3）与网络连接。

```bash
# 进入检测引擎目录，创建虚拟环境并安装 CPU 版 PyTorch 与依赖
cd packages/detection-engine
python3 -m venv .venv
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu \
  torch==2.16.0+cpu torchvision==0.29.2+cpu
.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  ultralytics==8.4.99 numpy==2.5.5 opencv-python==5.1.0.95 pytest==9.2.0
.venv/bin/pip install --no-deps -e .
```

之后的命令都在 `packages/detection-engine` 目录执行。如果 `python3 -m venv` 提示缺少 `ensurepip`，可先安装系统包 `python3.12-venv`，或参考仓库根目录 `README.md` 中使用已有 venv 的 pip 安装方式。`torch`/`torchvision` 需要从 PyTorch CPU 索引安装，避免拉取大型 CUDA 依赖；`requirements.txt` 也提供相同版本锁定。

### 准备预训练权重

权重默认路径为 `packages/detection-engine/weights/yolov8n.pt`，文件不随仓库提交。

```bash
# 检查权重文件是否已存在
ls -l weights/yolov8n.pt
```

提示文件不存在时，在 `packages/detection-engine` 目录执行：

```bash
# 从 HuggingFace 镜像下载 YOLOv8n 预训练权重
mkdir -p weights
curl -L --fail -o weights/yolov8n.pt \
  https://hf-mirror.com/Ultralytics/YOLOv8/resolve/main/yolov8n.pt
```

确认下载完整：

```bash
# 校验权重文件 SHA-256，预期与下面记录的哈希一致
sha256sum weights/yolov8n.pt
```

预期 SHA-256 为 `31e20dde3def09e2cf938c7be6fe23d9150bbbe503982af13345706515f2ef95`（文件大小 6,534,387 字节）。权重缺失时构造引擎会抛出 `ModelLoadError`，不会使用伪造参数。

## 检测单张图片

示例命令使用本地 WILDTRACK 样本帧；该图片不随仓库提交，准备方式见 [WILDTRACK 实验说明](experiments/wildtrack/README.md)，也可以把路径替换为任意本地 JPEG/PNG。

```bash
# 对单张图片执行检测并输出标准化 JSON
.venv/bin/python examples/detect_single.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C2/00000325.png \
  --capture-id 550e8400-e29b-41d4-a716-446655440000 --camera-id CAM_002
```

成功标志：终端输出包含 `capture_id`、`camera_id`、`image_size`、`boxes`、`person_count`、`model_version`、`config_hash` 和 `inference_ms` 的 JSON。

### 批量检测与可视化

以下命令都需要本机已有样本图片路径，执行目录为 `packages/detection-engine`。

```bash
# 流式批量检测 C5 目录前 3 张图片
.venv/bin/python examples/detect_batch.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C5 --limit 3
```

```bash
# 将单张图片的检测框可视化到指定输出路径（引擎默认不保存图片）
.venv/bin/python examples/visualize_detection.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C5/00000895.png \
  --camera-id CAM_005 --output /tmp/detection_visualization.png
```

成功标志：批量命令逐张输出检测 JSON；可视化命令在 `/tmp/detection_visualization.png` 生成带检测框的图片。

## 在代码中调用

```python
from crowdlens_detection import DetectionContext, DetectionEngine, InferenceConfig

engine = DetectionEngine(
    model_path="packages/detection-engine/weights/yolov8n.pt",
    config=InferenceConfig(),
)
result = engine.detect(
    "datasets/wildtrack/Wildtrack_dataset/Image_subsets/C2/00000325.png",
    DetectionContext(capture_id="550e8400-e29b-41d4-a716-446655440000", camera_id="CAM_002"),
)
payload = result.to_dict()
```

- `detect(image, context)`：`image` 可以是路径字符串、`Path`（OpenCV 解码为 BGR uint8）或 `H×W×3` BGR `uint8` numpy 数组；
- `detect_batch(items)`：接收 `(image, context)` 可迭代对象并返回生成器，逐张解码、推理与产出，不一次加载整批图片；
- 非法输入抛出 `InvalidImageError`（文件不存在、空文件、无法解码、非三通道/非 uint8 等）；模型缺失或加载失败抛出 `ModelLoadError`；
- 权重路径可通过 `model_path` 参数、环境变量 `CROWDLENS_YOLO_WEIGHTS` 或默认路径覆盖。

## 设计说明

### 默认推理配置

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `confidence` | `0.35` | 基准权重默认值；Server 检测到微调权重 `crowdlens_wildtrack_dense.pt` 时默认使用 `0.20`，可通过 `CROWDLENS_YOLO_CONFIDENCE` 覆盖（参数扫描与微调见实验说明） |
| `iou` | `0.45` | NMS IoU 阈值 |
| `imgsz` | `640` | YOLOv8n 推理输入尺寸，Ultralytics 自动 letterbox 并还原原图坐标 |
| `max_det` | `300` | 单图最大检测框数量，覆盖高密度场景 |
| `classes` | `[0]` | 固定 COCO `person` 类，只输出人体框 |
| `agnostic_nms` | `False` | 关闭类别无关 NMS |
| `device` | `"cpu"` | 默认 CPU 推理；可传 `cuda:0` 等配置 GPU（本机未验证） |

`config_hash` 由 `inference_config` 的确定性 JSON（`sort_keys=True, separators=(",", ":")`，UTF-8）计算 SHA-256；`model_version` 为 `<权重文件名>:sha256:<权重 SHA-256>`，用于追溯实际模型与配置版本。

### 输出契约与数据库字段映射

标准化 `DetectionResult` JSON 示例见 `examples/detection_result.example.json`，字段与 Server `detection_result` 表的映射：

| DetectionResult 字段 | `detection_result` 表字段 | 说明 |
| --- | --- | --- |
| 无（Server 生成 UUID） | `detection_id` | 持久化层生成主键 |
| `capture_id` | `capture_id` | 由 `DetectionContext` 传入，对应 `photo.capture_id` |
| `camera_id` | 不直接入库 | 用于校验并追溯 `photo.camera_id` |
| `image_size` | 不直接入库 | 对应 `photo.width/height`，校验检测框坐标与图像尺寸一致 |
| `boxes` | `boxes`（JSON） | 元素为 `{"x1","y1","x2","y2","confidence"}`，原图像素坐标 xyxy |
| `person_count` | `person_count` | 等于 `len(boxes)`，零人合法为 0 与空数组 |
| `model_version` | `model_version` | 权重文件与 SHA-256，长度小于 128 |
| `inference_config` | `inference_config`（JSON） | 实际推理参数字典 |
| `config_hash` | `config_hash` | 推理配置确定性序列化的 SHA-256 |
| `inference_ms` | `inference_ms` | 单次 `model.predict` 耗时（毫秒，非负） |
| 无（Server 生成） | `created_at` | 持久化时写入服务器 UTC 时间 |

`result.to_dict()` 可直接 JSON 序列化与读取；检测失败（如 `InvalidImageError`、`ModelLoadError`）不返回零人结果，也不应写入 `detection_result`。

### 内存与并发策略

- 模型权重在 `DetectionEngine.__init__` 中加载一次，后续 `detect` 复用同一个模型对象；权重 SHA-256 只在构造时计算一次；
- 同一 Engine 实例内用 `threading.Lock` 串行化推理，避免多线程同时调用 Ultralytics 模型造成状态竞争；需要并行时创建多个 Engine 实例（每个实例加载一份模型，内存相应增加），禁止无控制地为每个请求加载新模型；
- 提取标量检测框后立即释放 Ultralytics 输出对象，不保留输入图像引用与模型张量；批量接口生成器逐张处理；
- 在本机 CPU（i5-13500H，YOLOv8n，1920×1080，30 张）实测：稳定推理均值约 29.8 ms/张，批量 30 张总耗时约 1.8 s，峰值 RSS 约 526 MB，预热后 RSS 保持约 525 MB 稳定。完整数据见 [WILDTRACK 实验说明](experiments/wildtrack/README.md)。

### 实测环境与版本

| 项目 | 版本 / 说明 |
| --- | --- |
| Python | 3.12.3 |
| 推理硬件 | 13th Gen Intel Core i5-13500H，16 逻辑核心，15.6 GiB 内存，CPU 推理 |
| PyTorch / torchvision | `2.16.0+cpu` / `0.29.2+cpu` |
| Ultralytics | `8.4.99`（AGPL-3.0） |
| NumPy / OpenCV / Pillow | `2.5.5` / `opencv-python==5.1.0.95` / `13.0.0` |
| pytest | `9.2.0` |

## 运行测试

以下命令都在 `packages/detection-engine` 目录执行；自动化测试包含真实推理，需要已准备权重与本地实验图片。

```bash
# 运行检测引擎自动化测试（本机已有权重与样本时预期 18 passed）
.venv/bin/python -m pytest tests -q
```

## 实验与结果

完整的 WILDTRACK 数据准备、精度对比、失败样本、性能与内存记录见 [WILDTRACK YOLOv8n 检测实验](experiments/wildtrack/README.md)。实验样本、权重与可视化输出都保存在本地被忽略的 `datasets/` 与 `weights/` 目录，不提交 Git。阶段的 Review 记录见 [Phase 2.2 报告](../../docs/stages/phase-02-2.md)。

## 技术栈与许可

Python 3.11+、Ultralytics YOLOv8n、PyTorch（CPU）、NumPy、OpenCV、Pillow。Ultralytics 包为 AGPL-3.0；权重随 Ultralytics 发布，课程/研究使用需遵守 AGPL-3.0，分发或网络服务衍生代码需开源，商用需另行评估授权。
