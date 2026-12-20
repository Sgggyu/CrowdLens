# CrowdLens Detection Engine

独立、可复用、可测试的人员检测算法包，基于 YOLOv8n COCO 预训练模型（`person` 类，类 ID 0），输出**人体检测框**而非人头框。本包不导入 FastAPI、SQLite、MinIO、Redis、Android 或 MQTT，可单机独立运行。

## 依赖安装与权重使用

### 软件版本（实测环境）

| 项目 | 版本 / 说明 |
| --- | --- |
| Python | 3.12.3 |
| 推理硬件 | 13th Gen Intel Core i5-13500H，16 逻辑核心，15.6 GiB 内存，CPU 推理（`torch.cuda.is_available() == False`） |
| PyTorch | `2.16.0+cpu`（CPU 版） |
| torchvision | `0.29.2+cpu` |
| Ultralytics | `8.4.99`（License: AGPL-3.0） |
| NumPy | `2.5.5` |
| OpenCV | `opencv-python==5.1.0.95`（`cv2.__version__ == 5.1.0`） |
| Pillow | `13.0.0` |
| pytest | `9.2.0` |

安装步骤（在 `packages/detection-engine` 目录，使用清华源与 PyTorch CPU 源）：

```bash
python3 -m venv .venv
# 当前机器基础 Python 缺少 ensurepip 时，可复用已有 venv 的 pip:
# /path/to/python -m venv --without-pip .venv
# /path/to/pip --python .venv/bin/python install pip
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu \
  torch==2.16.0+cpu torchvision==0.29.2+cpu
.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  ultralytics==8.4.99 numpy==2.5.5 opencv-python==5.1.0.95 pytest==9.2.0
.venv/bin/pip install --no-deps -e .
```

> 也可用 `requirements.txt` 安装；`torch` / `torchvision` 必须从 PyTorch CPU 索引安装，避免拉取不必要的大型 CUDA 依赖。GPU 可用时可将 `InferenceConfig(device="cuda:0")` 传入启用（本机未验证 GPU 路径）。

### 预训练权重

| 项目 | 记录 |
| --- | --- |
| 模型 | YOLOv8n COCO pretrained（80 类，`person` 为类 0） |
| 结构信息 | 129 layers，3,157,200 parameters，8.9 GFLOPs |
| 权重来源 | `https://huggingface.co/Ultralytics/YOLOv8/blob/main/yolov8n.pt` 的镜像 `https://hf-mirror.com/Ultralytics/YOLOv8/resolve/main/yolov8n.pt`（本机从该镜像下载，2026-12-19） |
| 官方发布地址（备选） | `https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt`（本机直连 GitHub 超时，未使用） |
| 本地权重路径 | `packages/detection-engine/weights/yolov8n.pt`（被 `.gitignore` 忽略，不提交 Git） |
| 文件大小 | 6,534,387 字节 |
| SHA-256 | `31e20dde3def09e2cf938c7be6fe23d9150bbbe503982af13345706515f2ef95` |
| 许可与限制 | Ultralytics 包为 AGPL-3.0；权重随 Ultralytics 发布，用于课程/研究需遵守 AGPL-3.0（分发或网络服务衍生代码需开源），商用需另行评估授权 |

可通过 `model_path` 参数、环境变量 `CROWDLENS_YOLO_WEIGHTS` 或默认路径覆盖权重位置。权重缺失时 `DetectionEngine` 会抛出 `ModelLoadError` 并提示下载路径，不会自动使用伪造参数。

## 接口与默认配置

```python
from crowdlens_detection import DetectionContext, DetectionEngine, InferenceConfig

engine = DetectionEngine(
    model_path="packages/detection-engine/weights/yolov8n.pt",
    config=InferenceConfig(),  # 默认配置见下表
)
result = engine.detect(
    "datasets/wildtrack/WildtrackDataset/Image_subsets/C2/00000325.png",
    DetectionContext(capture_id="...", camera_id="CAM_002"),
)
payload = result.to_dict()
```

- `detect(image, context)`：`image` 可为 `str`/`Path`（OpenCV 解码为 BGR uint8）或 `H×W×3` BGR `uint8` numpy 数组；`context` 为可选的 `DetectionContext(capture_id, camera_id)`。
- `detect_batch(items)`：接收 `(image, context)` 可迭代对象并返回生成器，逐张解码/推理/产出，不一次加载整个数据集图像。
- 非法输入抛出 `InvalidImageError`（文件不存在、空文件、无法解码、非三通道/非 uint8 等）；模型缺失/加载失败抛出 `ModelLoadError`。

### 默认推理配置（WILDTRACK 实测选定）

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `confidence` | **0.40** | 在 30 张 WILDTRACK C2/C5/C6 图片上 MAE 与 F1 最优（见实验报告） |
| `iou` | 0.45 | NMS IoU 阈值 |
| `imgsz` | 640 | YOLOv8n 推理输入尺寸（Ultralytics 自动 letterbox 并还原原图坐标） |
| `max_det` | 300 | 单图最大检测框数量，覆盖高密度场景 |
| `classes` | `[0]` | 固定 COCO `person` 类，仅输出人体框 |
| `agnostic_nms` | `False` | 类别无关 NMS 关闭 |
| `device` | `"cpu"` | CPU 推理；可用 `cuda:0` 等配置 GPU |

`config_hash` 使用 `inference_config` 的确定性 JSON 序列化（`sort_keys=True, separators=(",", ":")`, UTF-8）计算 SHA-256；`model_version` 为 `<权重文件名>:sha256:<权重 SHA-256>`，可追溯权重版本。

## 输出契约与 `detection_result` 字段映射

标准化 `DetectionResult` JSON 示例见 `examples/detection_result.example.json`，字段与 Phase 2.1 `detection_result` 表映射如下：

| DetectionResult 字段 | `detection_result` 表字段 | 转换说明 |
| --- | --- | --- |
| 无（Server 生成 UUID） | `detection_id` | 持久化层生成主键 |
| `capture_id` | `capture_id` | 由 `DetectionContext` 传入，对应 `photo.capture_id` 外键 |
| `camera_id` | 不直接入库（用于校验/追溯 `photo.camera_id`） | `photo` 表已有 camera_id，持久化时可校验一致性 |
| `image_size` | 不直接入库（对应 `photo.width/height`） | 校验检测框坐标与原始图像尺寸一致 |
| `boxes` | `boxes` (JSON) | 列表元素为 `{"x1","y1","x2","y2","confidence"}`，原图像素坐标 xyxy |
| `person_count` | `person_count` | 等于 `len(boxes)`，零人合法为 0 + 空数组 |
| `model_version` | `model_version` | 权重文件 + SHA-256，长度小于 128 |
| `inference_config` | `inference_config` (JSON) | 实际推理参数字典 |
| `config_hash` | `config_hash` | 确定性 JSON 序列化的 SHA-256（64 位十六进制） |
| `inference_ms` | `inference_ms` | 单次 `model.predict` 耗时（毫秒，非负） |
| 无（Server 生成） | `created_at` | 持久化时写入服务器 UTC 时间 |

`result.to_dict()` 可直接 `json.dumps`/`json.loads` 无损往返；持久化时把 `boxes` 数组和各字段写入表即可。检测失败（如 `InvalidImageError`、`ModelLoadError`）不返回零人结果，也不应写入 `detection_result`。

## 示例命令

```bash
cd packages/detection-engine
# 单张图片检测（输出标准化 JSON）
.venv/bin/python examples/detect_single.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C2/00000325.png \
  --capture-id 550e8400-e29b-41d4-a716-446655440000 --camera-id CAM_002

# 多张图片流式批量检测
.venv/bin/python examples/detect_batch.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C5 --limit 3

# 检测框可视化（显式指定输出路径，引擎默认不保存图片）
.venv/bin/python examples/visualize_detection.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C5/00000895.png \
  --camera-id CAM_005 --output /tmp/detection_visualization.png
```

## 性能、内存与并发策略

- 模型权重在 `DetectionEngine.__init__` 中加载一次，后续 `detect` 复用同一个模型对象；权重文件 SHA-256 只在构造时计算一次。
- 同一 Engine 实例内使用 `threading.Lock` 将推理串行化，避免多线程同时调用 Ultralytics 模型造成内部状态竞争；如需并行可创建多个 Engine 实例（每个实例加载一份模型，内存相应增加），禁止每请求无控制加载新模型。
- 推理结果仅提取标量框坐标后立即释放 Ultralytics 输出对象，不保留输入图像引用或模型张量；批量接口使用生成器惰性处理。
- 实测（本机 CPU，YOLOv8n 1920×1080，30 张图）：模型冷启动约 630 ms，首次推理约 800 ms（含预热），稳定推理均值约 29.8 ms/张，批量 30 张总墙钟约 1.8 s（含图片读取，平均约 59.9 ms/张），内存峰值约 526 MB，批量处理的 RSS 在预热后保持约 525 MB 稳定。详见 `experiments/wildtrack/README.md` 与 `docs/stages/phase-02-2.md`。

## 测试与实验

```bash
# 自动化测试（本机 .venv，权重与 30 张实验图已在本地时执行真实推理）
.venv/bin/python -m pytest tests -q
# WILDTRACK 样本提取与完整实验
.venv/bin/python experiments/wildtrack/prepare_wildtrack_samples.py
.venv/bin/python experiments/wildtrack/run_wildtrack_experiment.py \
  --visualize-dir ../../datasets/wildtrack_experiments/visualizations
```

实验样本、权重和可视化输出保存在本地被忽略的 `datasets/` 与 `weights/` 目录，不提交 Git。详细实验结果与 Review Gate 2 报告见 `docs/stages/phase-02-2.md` 与 `experiments/wildtrack/README.md`。
