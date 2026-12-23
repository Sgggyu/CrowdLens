# CrowdLens Detection Engine 模块说明（Phase 2.2）

本目录是独立人员检测算法包，不依赖 FastAPI、SQLite、MinIO、Redis、Android 或 MQTT；输出原图像素坐标下的人体检测框（不是人头框）。

## 文件职责

| 路径 | 职责 |
| --- | --- |
| `src/crowdlens_detection/engine.py` | 加载并复用 YOLOv8n 权重，提供 `DetectionEngine.detect` 与惰性 `detect_batch`，互斥锁串行化推理 |
| `src/crowdlens_detection/models.py` | `DetectionBox`、`ImageSize`、`DetectionContext`、`InferenceConfig`、`DetectionResult` 与确定性 `config_hash` |
| `src/crowdlens_detection/image_input.py` | 文件路径/OpenCV BGR 数组读取与输入校验 |
| `src/crowdlens_detection/visualization.py` | 仅在 Demo 显式调用时绘制检测框，引擎默认不保存图片 |
| `src/crowdlens_detection/errors.py` | `InvalidImageError`、`ModelLoadError` |
| `examples/detect_single.py` | 单张图片检测 Demo |
| `examples/detect_batch.py` | 生成器流式批量检测 Demo |
| `examples/visualize_detection.py` | 检测框可视化 Demo |
| `examples/detection_result.example.json` | 标准化 DetectionResult JSON 实际示例 |
| `experiments/wildtrack/` | WILDTRACK 样本提取、精度/性能/内存实验、参数网格扫描（`sweep_params.py`）与微调实验（`fine_tune_wildtrack.py`）及结果 JSON |
| `tests/` | 输入校验、模型复用、真实推理、流式批量、并发、DB JSON 映射测试 |
| `weights/` | 本地预训练权重目录（不提交 Git，`yolov8n.pt` 需按 README 下载） |

## 约束

- 保持算法包独立，不得导入 Server 数据库/API 模块。
- 禁止把模型内部缩放坐标当作原图坐标；必须输出原图 xyxy 坐标并校验 `orig_shape`。
- 权重只初始化一次并在 `DetectionEngine` 实例内复用；并发推理通过互斥锁串行化，禁止每个请求重复加载模型。
- 默认不保存绘制图片；批量处理使用生成器逐张读取，不积累解码图像与输出张量。
- 默认推理配置 `confidence=0.35`、`iou=0.45`、`imgsz=640`（2026-12-23 参数调查后调整）；Server 在服务层通过环境变量覆盖，不通过 API 暴露。
- 权重不提交 Git；实验图片/可视化输出保存在被忽略的 `datasets/`。
