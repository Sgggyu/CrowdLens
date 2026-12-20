# Phase 2.2 — Detection Engine Review Gate 2 报告

记录日期：2026-12-19

## 实施范围

按项目负责人 2026-12-19 的明确要求（“第二小阶段是比较独立的，也直接写了把 我一块review”），本次在保留 Review Gate 1 待正式审核状态的同时，一并完成 Phase 2.2 Detection Engine，供与 Phase 2.1 一起 Review。

已完成：

- 建立独立算法包 `packages/detection-engine/`，脱离 FastAPI、SQLite、MinIO、Redis、Android、MQTT 可独立运行。
- 以 YOLOv8n COCO `person` 类（类 ID 0）为基线实现 `DetectionEngine.detect(image, context) -> DetectionResult`，输出原图像素坐标 xyxy 人体框（非人头框）。
- 实现模型权重单次初始化与复用、互斥锁串行化并发推理、惰性生成器批量检测、输入图像明确错误、可视化独立 Demo、标准化 DetectionResult JSON 示例。
- 完成真实 WILDTRACK C2/C5/C6 10 帧 × 3 视角共 30 张图片检测实验，包含 6 组 confidence 阈值对比、人数 MAE/Precision/Recall/F1、失败样本、冷启动/稳定推理耗时与内存记录。
- 编写并实际运行 18 个自动化测试，全部通过；提供单图、批量、可视化 Demo 与实验脚本。

未实施（按阶段隔离要求）：Phase 2.3 正式上传 API、MinIO 持久化、查询接口与真实 Android 联调；未启动 Phase 3。未进行 YOLOv8s 对比（Prompt 为可选项；本机网络条件下优先保证 YOLOv8n 基线真实可用）。未在 GPU 上验证推理（本机 `torch.cuda.is_available() == False`，仅验证 CPU）。

## 文件清单

### 新增文件

| 文件 | 职责 |
| --- | --- |
| `packages/detection-engine/pyproject.toml`、`requirements.txt` | 算法包元数据与依赖版本锁定（CPU 版 torch 说明见 README） |
| `packages/detection-engine/README.md` | 依赖与权重说明、接口、默认配置、输出契约、DB 字段映射、性能/并发策略、示例命令 |
| `packages/detection-engine/AGENTS.md` | 模块文件职责与开发约束 |
| `packages/detection-engine/src/crowdlens_detection/__init__.py` | 包公开接口导出 |
| `packages/detection-engine/src/crowdlens_detection/models.py` | `DetectionBox`、`ImageSize`、`DetectionContext`、`InferenceConfig`、`DetectionResult`、`create_inference_config_hash` |
| `packages/detection-engine/src/crowdlens_detection/image_input.py` | 路径/数组图像读取与基础校验 |
| `packages/detection-engine/src/crowdlens_detection/engine.py` | YOLOv8n 模型加载、缓存、单图与流式批量推理 |
| `packages/detection-engine/src/crowdlens_detection/visualization.py` | 独立检测框可视化绘制函数 |
| `packages/detection-engine/src/crowdlens_detection/errors.py` | `InvalidImageError`、`ModelLoadError` |
| `packages/detection-engine/examples/detect_single.py` | 单张图片检测 Demo |
| `packages/detection-engine/examples/detect_batch.py` | 多张图片流式批量检测 Demo |
| `packages/detection-engine/examples/visualize_detection.py` | 检测框可视化 Demo |
| `packages/detection-engine/examples/detection_result.example.json` | 真实推理生成的标准化 DetectionResult JSON 示例 |
| `packages/detection-engine/experiments/wildtrack/prepare_wildtrack_samples.py` | 从官方归档修正 Zip64 偏移并提取标注与 C2/C5/C6 样本帧 |
| `packages/detection-engine/experiments/wildtrack/run_wildtrack_experiment.py` | WILDTRACK 精度、性能、内存实验脚本 |
| `packages/detection-engine/experiments/wildtrack/README.md` | 实验数据、环境、命令、结果与限制 |
| `packages/detection-engine/experiments/wildtrack/results/wildtrack_yolov8n_results.json` | 实验完整结果（文本 JSON，无图片） |
| `packages/detection-engine/tests/conftest.py` | 测试夹具（真实权重/样本路径与跳过条件） |
| `packages/detection-engine/tests/test_models_and_contract.py` | 配置校验、config_hash、DetectionResult 与 DB JSON 映射测试 |
| `packages/detection-engine/tests/test_image_input.py` | 输入读取与非法图像错误测试 |
| `packages/detection-engine/tests/test_detection_engine.py` | 真实推理、零人、非法输入、模型复用、流式批量、并发与可视化测试 |
| `docs/stages/phase-02-2.md` | 本 Review Gate 2 报告 |
| `REVIEW.md`（根目录） | 项目负责人可直接查看的 Review Gate 1 + Gate 2 汇总入口与复核命令 |

### 修改的已有文件

| 文件 | 修改内容 |
| --- | --- |
| `.gitignore` | 忽略 `packages/detection-engine/weights/`（模型权重不提交） |
| `apps/server/Prompt.md` | Phase 2.2 说明补充“按项目负责人要求与 Phase 2.1 一并实现供共同 Review，仍需审核”备注 |
| `README.md` | 增加 Phase 2.2 模块链接、检测 Demo/测试/实验命令、目录说明与 `REVIEW.md` 入口 |
| `AGENTS.md` | 更新当前里程碑为 Phase 2.1/2.2 待 Review，Phase 2.3 未启动 |

### 本地生成但不提交 Git 的产物

- 模型权重：`packages/detection-engine/weights/yolov8n.pt`（6,534,387 字节，SHA-256 `31e20dde3def09e2cf938c7be6fe23d9150bbbe503982af13345706515f2ef95`）。
- 实验数据：`datasets/wildtrack/Wildtrack_dataset/Image_subsets/{C2,C5,C6}/` 10 帧与 `annotations_positions/` 400 个 JSON。
- 可视化示例：`datasets/wildtrack_experiments/visualizations/C2_00000325_detection.png`、`C5_00000895_detection.png`、`C6_00000935_detection.png`（以及 Demo 输出 `C5_00000895_demo.png`）。

## 核心设计

1. **独立算法包与接口**：`DetectionEngine(model_path=None, config=None)` 在 `__init__` 中解析权重、计算权重 SHA-256 并加载一次 YOLO；`detect(image, context=None) -> DetectionResult` 支持文件路径、OpenCV BGR `H×W×3 uint8` 数组；`detect_batch(items)` 为生成器，逐张产出结果。算法包只依赖 numpy/opencv/ultralytics/torch，不导入任何后端基础设施模块。
2. **原图坐标保证**：Ultralytics 对 `np.ndarray`/路径输入返回的框已按 letterbox 还原到原图尺寸；代码额外校验 `prediction.orig_shape == (height, width)`，再将坐标裁剪到 `[0,width]×[0,height]` 并过滤退化/非有限框。`boxes` 元素为 `{x1,y1,x2,y2,confidence}`，按置信度降序输出。
3. **输出契约**：`DetectionResult` 包含 `capture_id`、`camera_id`、`image_size`、`boxes`、`person_count`、`model_version`、`inference_config`、`config_hash`、`inference_ms`；`__post_init__` 强制 `person_count == len(boxes)` 与 `inference_ms >= 0`。`model_version = "yolov8n.pt:sha256:<权重完整SHA256>"`；`config_hash` 对 `inference_config.to_dict()` 做 `sort_keys=True, separators=(",",":"), ensure_ascii=True` JSON 序列化后取 SHA-256。
4. **默认配置**：`confidence=0.40`、`iou=0.45`、`imgsz=640`、`max_det=300`、`classes=[0]`（固定 person）、`agnostic_nms=False`、`device="cpu"`。默认阈值由 WILDTRACK 30 张真实图片的实测结果选定（0.40 时人数 MAE 最小 5.37、F1 最高 0.527）。
5. **模型复用与并发策略**：权重每个 Engine 实例只加载一次，权重哈希只计算一次；同一实例内 `threading.Lock` 串行化 `model.predict`，明确“单实例共享模型串行推理，若需并行可创建多个实例（内存成倍增加），禁止每请求加载新模型”。输出提取后立即 `del predictions`，不保留输入图像、输出张量或绘制图片。
6. **错误处理**：`InvalidImageError` 覆盖文件不存在、空文件、解码失败、非 `H×W×3`、非 `uint8`、非支持类型；`ModelLoadError` 覆盖权重缺失、依赖缺失、模型加载失败；检测失败不会伪装成零人结果。
7. **输入校验与批量内存**：`detect_batch` 逐项消费 `(image, context)`，`create_items()` 使用生成器；单元测试用弱引用验证流式处理会释放前一张输入数组；基准实验 RSS 在预热后平稳。
8. **实验设计**：选取 10 个代表帧（低/高密度、小目标、重叠），同时评估 C2/C5/C6 共 30 张 1920×1080 图片；从全部 400 个标注文件统计可见/不可见人数；按 IoU≥0.5 贪心一对一匹配计算 TP/FP/FN；测试 6 个 confidence 阈值并记录失败样本；性能基准覆盖冷启动、首次推理、稳定推理、批量墙钟与 RSS 采样。

## 学习指南

- **YOLOv8 推理流程**：输入图片经 letterbox 缩放到 `imgsz=640`，模型输出类别概率与框偏移，经过 confidence 过滤、NMS（IoU 阈值 `iou`、`max_det` 上限、`classes=[0]` 只保留 person）后映射回原图尺寸。`result.boxes.xyxy` 与 `conf` 是原图像素坐标与置信度。
- **配置与哈希**：`InferenceConfig` 保存所有影响结果的参数；`config_hash` 是确定性 JSON 序列化后的 SHA-256，可和 `model_version` 一起作为检测结果唯一键 `(capture_id, model_version, config_hash)` 的组成部分，实现相同模型和配置复用已有结果。
- **模型生命周期**：权重加载和首次推理有明显冷启动开销（实测约 0.63 s + 0.80 s），稳定推理约 29.8 ms/张；因此应复用 Engine 实例而非每次新建。
- **内存观测**：`/proc/self/status` 的 `VmRSS` 用于批量采样，`resource.getrusage(...).ru_maxrss` 记录峰值；基线 RSS 含 torch/ultralytics 模块导入，模型加载与首次推理后分配推理缓冲区，后续批量处理保持平稳。约 527 MB 峰值中包含 PyTorch/Ultralytics/OpenCV 运行库开销，不是模型权重本身大小。
- **评估指标**：人数 MAE 是 `|预测人数 - 可见真实人数|` 的均值；人数偏差为带符号 `预测 - 真实`；框检测使用 IoU≥0.5 一对一匹配计算 TP/FP/FN，再计算 Precision、Recall、F1。标注中 `-1` 表示该视角不可见人员，已排除，避免把不可见人员当作漏检。
- **标注覆盖**：所选 30 张图片包含 417 个可见框、279 个不可见标注；每图人数 3–38；框高最小 98 px、62 个低于 120 px、156 个真实框与其他框 IoU>0.1，覆盖低/高密度、远距离小目标和拥挤重叠场景（标注无独立遮挡字段，以重叠作为代理）。
- **可视化分离**：引擎默认不保存图片；只有 `examples/visualize_detection.py` 显式调用 `draw_detection_boxes` 并写出 PNG。

## 自动化测试结果

以下均为 2026-12-19 实际执行结果：

### 1. 自动化测试

```bash
cd packages/detection-engine
.venv/bin/python -m pytest tests -q
```

```text
..................                                                       [100%]
18 passed in 3.09s
```

覆盖内容：

- 配置校验与 `config_hash` 确定性；`DetectionResult.to_dict()` 键集合、JSON 无损往返、零人结果、DB JSON 映射；
- 文件/数组图像读取、缺失文件、空文件、损坏文件、错误维度/类型/通道数、 不支持类型明确报错；
- 真实模型推理 C2/C5/C6 三视角图片：原图尺寸 1920×1080、框坐标在图像范围内、`person_count == len(boxes)`、模型版本权重哈希与 `config_hash`、context 透传；
- 空白图零人检测返回空数组/人数 0；
- 重复推理模型加载函数只调用一次；
- 生成器批量推理 3 张并验证第一张输入数组弱引用被释放；
- 两个线程并发调用同一 Engine 安全返回结果；
- 输出可无损转换并序列化为 `detection_result` 需要的 JSON 结构；
- 可视化绘制不修改原数组且输出尺寸一致；
- 独立运行验证：检测环境未安装 `fastapi`、`sqlalchemy`、`alembic`、`minio`、`redis`、`paho`（`importlib.util.find_spec` 均为 None）。

### 2. 静态编译

```bash
python3 -m compileall -q packages/detection-engine/src \
  packages/detection-engine/examples packages/detection-engine/tests \
  packages/detection-engine/experiments
```

通过（无输出）。

### 3. Demo 实际运行

- 单图 Demo（`examples/detect_single.py datasets/wildtrack/.../C2/00000325.png --capture-id ... --camera-id CAM_002`）成功输出标准化 JSON；默认配置 `confidence=0.40` 下该帧检测 8 人；预热后同帧 `inference_ms≈29.5 ms`，`config_hash=a2140f42daeab496eb21129ca39119e515015cee9aa9cda85465f7e473b7c7bf`；示例文件为 `examples/detection_result.example.json`。
- 批量 Demo（`examples/detect_batch.py .../C5 --limit 3`）实际输出：

```text
00000150.png camera=CAM_005 count=13 inference_ms=723.4
00000170.png camera=CAM_005 count=9 inference_ms=31.2
00000325.png camera=CAM_005 count=12 inference_ms=31.4
汇总: 图片数=3 总人数=34 平均人数=11.33 平均推理=262.0ms
```

首行 723.4 ms 包含首次推理预热开销，后两张稳定在约 31 ms。

- 可视化 Demo（`examples/visualize_detection.py .../C5/00000895.png --camera-id CAM_005 --output datasets/wildtrack_experiments/visualizations/C5_00000895_demo.png`）实际输出：`人数=14 推理耗时=720.6ms`，生成可视化 PNG。

### 4. WILDTRACK 实验结果（30 张 1920×1080 图片，C2/C5/C6，FPS/设备见下）

环境：13th Gen Intel(R) Core(TM) i5-13500H，16 逻辑核心，15.6 GiB 内存，无可用 GPU；Python 3.12.3，torch 2.16.0+cpu，torchvision 0.29.2+cpu，ultralytics 8.4.99（AGPL-3.0），numpy 2.5.5，opencv-python 5.1.0.95。

| confidence | Precision | Recall | F1 | 人数 MAE | 人数偏差 | TP / FP / FN |
| --- | --- | --- | --- | --- | --- | --- |
| 0.15 | 0.4210 | 0.5875 | 0.4905 | 8.5000 | +5.50 | 245 / 337 / 172 |
| 0.25 | 0.4695 | 0.5540 | 0.5083 | 6.4333 | +2.50 | 231 / 261 / 186 |
| **0.40（默认）** | 0.5526 | 0.5036 | **0.5270** | **5.3667** | -1.23 | 210 / 170 / 207 |
| 0.50 | 0.6411 | 0.4412 | 0.5227 | 6.6000 | -4.33 | 184 / 103 / 233 |
| 0.60 | 0.7286 | 0.3477 | 0.4708 | 8.0667 | -7.27 | 145 / 54 / 272 |
| 0.70 | 0.8308 | 0.2590 | 0.3949 | 9.6333 | -9.57 | 108 / 22 / 309 |

默认 `confidence=0.40` 的按视角结果：c2 MAE 2.6 / P 0.6230 / R 0.7308；c5 MAE 4.4 / P 0.4355 / R 0.5745；c6 MAE 9.1 / P 0.5970 / R 0.3653。最差样本为 `frame 935 / c6`（真实 38，预测 13，漏检 26，误差 -25）；`frame 910 / c6`（真实 34，预测 13，漏检 22，误差 -21）；`frame 895 / c6`（真实 29，预测 13，漏检 19，误差 -16）。低密度 c5 在低阈值下存在明显误检。

性能与内存（同一 Engine 复用、默认配置、30 张图片流式读取）：

| 指标 | 实测值 |
| --- | --- |
| 模型冷启动（Engine 构造含权重加载与 SHA-256） | 630.55 ms |
| 首次推理（含预热） | 799.75 ms |
| 稳定推理 `model.predict` | 均值 29.79 ms，中位数 29.69 ms，范围 27.91–33.88 ms |
| 批量 30 张总墙钟 | 1798.07 ms（平均 59.94 ms/张，含图片读取） |
| 导入依赖后基线 RSS | 306.60 MB |
| 模型加载后 RSS | 361.92 MB |
| 批量开始 RSS / 结束 RSS / 峰值 RSS | 510.62 / 525.12 / 526.46 MB |
| 批量 RSS 采样（每 5 张） | 510.54 → 525.11 → 525.11 → 525.12 → 525.12 → 525.12 MB |

完整结果见 `packages/detection-engine/experiments/wildtrack/results/wildtrack_yolov8n_results.json`。

未执行项：GPU 推理验证、YOLOv8s 对比实验、全量 400 帧/400 视角全部图片实验、Phase 2.3 集成测试。无失败测试。

## 人工 Review 指南

在仓库根目录执行；也可直接查看根目录 `REVIEW.md` 汇总。

### 1. 检查文件与权重

```bash
ls packages/detection-engine/weights/yolov8n.pt
sha256sum packages/detection-engine/weights/yolov8n.pt
# 预期: 31e20dde3def09e2cf938c7be6fe23d9150bbbe503982af13345706515f2ef95
```

- 依赖与权重说明：`packages/detection-engine/README.md`
- 算法包源码：`packages/detection-engine/src/crowdlens_detection/`
- 输出示例：`packages/detection-engine/examples/detection_result.example.json`
- 实验报告：`packages/detection-engine/experiments/wildtrack/README.md` 与结果 JSON

### 2. 运行自动测试

```bash
cd packages/detection-engine
.venv/bin/python -m pytest tests -q
```

预期：`18 passed`（本机权重与 C2/C5/C6 样本帧已存在；若缺少权重/样本会明确 skip 并给出准备说明）。

### 3. 运行三个 Demo

```bash
cd packages/detection-engine
.venv/bin/python examples/detect_single.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C2/00000325.png \
  --capture-id 550e8400-e29b-41d4-a716-446655440000 --camera-id CAM_002

.venv/bin/python examples/detect_batch.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C5 --limit 3

.venv/bin/python examples/visualize_detection.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C5/00000895.png \
  --camera-id CAM_005 --output /tmp/crowdlens_detection.png
```

预期：单图输出包含 `image_size` 1920×1080、`boxes` 列表、`person_count`、`model_version`、`inference_config`、`config_hash`、`inference_ms`；批量输出逐张人数与汇总；可视化输出图片路径及人数。

### 4. 复跑 WILDTRACK 实验（可选）

```bash
cd packages/detection-engine
.venv/bin/python experiments/wildtrack/prepare_wildtrack_samples.py
.venv/bin/python experiments/wildtrack/run_wildtrack_experiment.py \
  --visualize-dir ../../datasets/wildtrack_experiments/visualizations
```

预期：打印 30 张样本、6 组 confidence 的 MAE/Precision/Recall/F1、性能与内存摘要，并写回 `experiments/wildtrack/results/wildtrack_yolov8n_results.json`；可视化图片写入 `datasets/wildtrack_experiments/visualizations/`（已被 Git 忽略）。

### Review Gate 2 检查项对应证据

| 检查项 | 证据 |
| --- | --- |
| 1. 脱离后端基础设施独立运行 | 检测环境无 fastapi/sqlalchemy/alembic/minio/redis/paho；`test_engine_is_independent_of_backend_infrastructure`；所有 Demo/测试仅依赖算法包 |
| 2. C2、C5、C6 正常推理 | `test_engine_detects_wildtrack_views`；实验 30 张 C2/C5/C6 图片 |
| 3. 框坐标与原图尺寸一致 | `_extract_boxes` 校验 `orig_shape` 并裁剪；`test_engine_detects_wildtrack_views` 检查 0≤坐标≤1920/1080 |
| 4. 人数与有效框数量一致 | `DetectionResult.__post_init__`；`test_detection_result_rejects_person_count_mismatch`；引擎测试断言 |
| 5. 零人图片返回空结果 | `test_zero_person_image_returns_empty_result`；`test_zero_person_result_is_valid_mapping` |
| 6. 非法图像明确错误 | `test_invalid_image_produces_clear_error`、`test_image_input.py` 各类非法输入 |
| 7. 重复推理不重复初始化模型 | `test_repeated_detection_initializes_model_once`（包装真实加载函数计数=1） |
| 8. 批量推理不无界积累 | 生成器 `detect_batch` + `test_batch_detection_streams_and_releases_input_images` 弱引用验证 + RSS 平稳采样 |
| 9. 输出无损转换 DB JSON | `test_detection_result_to_dict_is_json_lossless_mapping`、`test_engine_output_maps_losslessly_to_database_json`；示例 JSON |

## 风险与限制

- **模型许可**：Ultralytics 及 YOLOv8n 权重为 AGPL-3.0，课程/研究使用需遵守；若后续分发或提供网络服务，需评估开源义务或商用授权；需引用 Ultralytics / WILDTRACK 数据来源。
- **权重获取**：本机无法直连 GitHub release，权重从 `hf-mirror` 的 `Ultralytics/YOLOv8` 镜像获取；本地保存 SHA-256 与大小，权重不提交 Git；其他环境需自行下载并核对哈希。
- **单图精度限制**：WILDTRACK 高密度视角 c6 的召回率在默认阈值下仅 0.365，远距离小目标漏检明显；低阈值会在 c5 等视角产生较多误检；默认 `confidence=0.40` 是 MAE 与 F1 的折中，不能将该单图结果等同于最终多视角融合精度要求。
- **样本规模**：实验仅选 10 帧 × 3 视角共 30 张，覆盖 3–38 人、最小框高 98 px、重叠场景，但不是全量 400 帧；结论是当前样本实测，不外推到全量数据。
- **标注遮挡**：WILDTRACK 标注无独立遮挡/截断标志，本报告用框重叠（IoU>0.1）作为拥挤代理；不可见人员以坐标 `-1` 排除。
- **硬件与性能**：仅实测本机 Intel i5-13500H CPU 路径（torch 2.16.0+cpu），GPU 路径未验证；性能/内存数值依赖硬件与依赖版本，不能当作其他环境保证。
- **模型对比**：未纳入 YOLOv8s 或其他轻量模型对比（Prompt 为可选项）。
- **集成未完成**：Detection Engine 尚未接入 Server 上传流程、MinIO 与 `detection_result` 持久化；Phase 2.3 未实施。
- **权重与实验数据不提交**：本地权重、提取帧、实验可视化图片被 `.gitignore`/`datasets/` 规则排除；仅提交代码、文档、协议示例与纯文本结果 JSON。

## 下一阶段建议

等待项目负责人审核 Review Gate 1 与 Review Gate 2。两项均获明确批准后再启动 **Phase 2.3 Storage & Integration**：实现 FastAPI 上传接口、MinIO 持久化、SQLite 写入与查询接口，将 `DetectionEngine` 接入 `POST /api/v1/captures` 对应的检测流程并写入 `detection_result` 表，完成 10 组 30 张真实链路与真实手机未标定拍照联调；在此之前不得启动 Phase 2.3 或 Phase 3。

## Review 状态

**WAITING_FOR_REVIEW**（Phase 2.1 Review Gate 1 与 Phase 2.2 Review Gate 2 均等待项目负责人审核；Phase 2.3 尚未启动）
