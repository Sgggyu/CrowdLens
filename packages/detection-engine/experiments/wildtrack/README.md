# WILDTRACK YOLOv8n 检测实验

本实验使用官方 WILDTRACK 数据集 C2、C5、C6 三个视角的真实 PNG 帧与逐视角标注，评估 YOLOv8n COCO 预训练模型的人员检测精度、人数误差、推理耗时与内存占用。

当前结论：30 张样本上 `confidence=0.40` 的人数 MAE 最低（5.37）、F1 最高（0.527）；`confidence=0.35` 提高召回并改善计数偏差（见下方参数网格与微调实验）。高密度视角 c6 的召回率明显偏低，低/中密度视角可用性较好。单图检测精度不等同于多视角融合系统的验收精度。

## 复现实验

以下实验命令都在 `packages/detection-engine` 目录执行，运行前需先按 [检测引擎 README](../../README.md) 创建虚拟环境、安装依赖并准备 `weights/yolov8n.pt`；同时需要本地已有官方归档 `datasets/Wildtrack_dataset_full.zip`（约 6.8 GB，不提交 Git）。

### 1. 准备实验样本与标注

```bash
# 从本地归档提取 10 个代表帧的 C2/C5/C6 图像与全部 400 帧标注
.venv/bin/python experiments/wildtrack/prepare_wildtrack_samples.py

# 需要 Simulator 按导入张数使用超过 10 张时，提取 C2/C5/C6 归档内全部 401 帧（约 3.2 GB）
.venv/bin/python experiments/wildtrack/prepare_wildtrack_samples.py --all-frames
```

成功标志：`../../datasets/wildtrack/Wildtrack_dataset/` 下出现 `annotations_positions/` 与 `Image_subsets/{C2,C5,C6}/`；默认每个视角 10 张 PNG，加 `--all-frames` 后每个视角 401 张 PNG。归档缺少 Zip64 记录，脚本会自动尝试修正 4GB 偏移。

### 2. 运行实验

```bash
# 执行 30 张图片的 YOLOv8n 检测评估并生成本地可视化图片
.venv/bin/python experiments/wildtrack/run_wildtrack_experiment.py \
  --visualize-dir ../../datasets/wildtrack_experiments/visualizations
```

成功标志：终端输出各置信度指标，结果写入 `experiments/wildtrack/results/wildtrack_yolov8n_results.json`（仓库内已提交该结果文件）；本地忽略目录 `datasets/wildtrack_experiments/visualizations/` 生成可视化图片。

## 数据准备说明

所选帧为 `150, 170, 325, 350, 785, 895, 910, 935, 1560, 1820`，覆盖低密度、高密度、小目标与相互重叠场景。可见人员统计规则为 `xmin/ymin >= 0` 且 `xmax > xmin`、`ymax > ymin`，不可见标注 `-1` 不参与计算：

- 30 张图片，可见真实框 417 个，不可见标注 279 个；
- 每图可见人数范围 3–38，均值 13.9；c2 为 4–15（均值 10.4），c5 为 3–17（均值 9.4），c6 为 12–38（均值 21.9）；
- 标注框高度最小 98 px、P10 114.6 px、中位数 231 px；低于 120 px 的有 62 个；与同图其他真实框 IoU>0.1 的真实框有 156 个，用于覆盖小目标与遮挡拥挤场景（标注文件无独立遮挡标志，以框重叠作为拥挤度代理）。

## 环境与模型

- 硬件：13th Gen Intel Core i5-13500H，16 逻辑核心，15.6 GiB 内存，无可用 GPU（`torch.cuda.is_available() == False`）；
- 软件：Python 3.12.3、torch 2.16.0+cpu、torchvision 0.29.2+cpu、ultralytics 8.4.99（AGPL-3.0）、numpy 2.5.5、opencv-python 5.1.0.95（cv2 5.1.0）、Pillow 13.0.0；
- 权重：`weights/yolov8n.pt`，6,534,387 字节，SHA-256 `31e20dde3def09e2cf938c7be6fe23d9150bbbe503982af13345706515f2ef95`，来源 `https://hf-mirror.com/Ultralytics/YOLOv8/resolve/main/yolov8n.pt`；
- 模型结构：129 layers，3,157,200 parameters，8.9 GFLOPs；COCO 80 类，仅取 `person`（类 0）。

## 精度结果

评估方法：预测框按置信度降序与同一视角可见真实框按 IoU≥0.5 贪心一对一匹配；不可见标注不参与计算。固定 `iou=0.45`、`imgsz=640`、`max_det=300`、`device=cpu`，仅改变 `confidence`：

| confidence | 图片数 | 真实框数 | 预测框数 | TP | FP | FN | Precision | Recall | F1 | 人数 MAE | 人数偏差(预测-真实) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.15 | 30 | 417 | 582 | 245 | 337 | 172 | 0.4210 | 0.5875 | 0.4905 | 8.5000 | +5.50 |
| 0.25 | 30 | 417 | 492 | 231 | 261 | 186 | 0.4695 | 0.5540 | 0.5083 | 6.4333 | +2.50 |
| **0.40（默认）** | 30 | 417 | 380 | 210 | 170 | 207 | 0.5526 | 0.5036 | **0.5270** | **5.3667** | -1.23 |
| 0.50 | 30 | 417 | 287 | 184 | 103 | 233 | 0.6411 | 0.4412 | 0.5227 | 6.6000 | -4.33 |
| 0.60 | 30 | 417 | 199 | 145 | 54 | 272 | 0.7286 | 0.3477 | 0.4708 | 8.0667 | -7.27 |
| 0.70 | 30 | 417 | 130 | 108 | 22 | 309 | 0.8308 | 0.2590 | 0.3949 | 9.6333 | -9.57 |

默认 `confidence=0.40` 的按视角拆分：

| 视角 | 图片数 | 真实框 | 预测框 | Precision | Recall | 人数 MAE |
| --- | --- | --- | --- | --- | --- | --- |
| c2 | 10 | 104 | 122 | 0.6230 | 0.7308 | 2.6 |
| c5 | 10 | 94 | 124 | 0.4355 | 0.5745 | 4.4 |
| c6 | 10 | 219 | 134 | 0.5970 | 0.3653 | 9.1 |

典型失败样本（默认 `confidence=0.40`）：

- `frame 935 / c6`：真实 38，预测 13，漏检 26、误检 1，人数误差 -25；密集远距离小目标大量漏检；
- `frame 910 / c6`：真实 34，预测 13，漏检 22、误检 1，误差 -21；
- `frame 895 / c6`：真实 29，预测 13，漏检 19、误检 3，误差 -16；
- 低密度视角存在误检：如 `frame 170 / c5`、`frame 325 / c5` 在较低阈值下误检较多，提高到 0.40 后明显减少。

结论：YOLOv8n 在 WILDTRACK 单视角低/中密度视角上有一定可用性，但高密度视角 c6 召回率明显偏低；提高置信度可减少误检、降低 MAE，但会牺牲召回。默认选取 `confidence=0.40` 以兼顾 F1（0.527）与人数 MAE（5.37）。

## 性能与内存结果

基准测试复用同一 Engine（默认配置），30 张 1920×1080 图片逐张流式读取：

| 指标 | 实测值 |
| --- | --- |
| 模型冷启动（Engine 构造，含权重加载与 SHA-256） | 630.55 ms |
| 首次推理（含预热） | 799.75 ms |
| 稳定推理 `model.predict` 耗时 | 均值 29.79 ms，中位数 29.69 ms，最小 27.91 ms，最大 33.88 ms |
| 批量 30 张总墙钟 | 1798.07 ms（平均 59.94 ms/张，含图片读取） |
| 导入依赖后基线 RSS | 306.60 MB |
| 模型加载后 RSS | 361.92 MB |
| 预热后/批量开始 RSS | 510.62 MB |
| 批量结束 RSS | 525.12 MB |
| 峰值 RSS | 526.46 MB |
| 批量 RSS 采样（每 5 张） | 5: 510.54，10: 525.11，15: 525.11，20: 525.12，25: 525.12，30: 525.12 MB |

批量处理中 RSS 在预热后基本平稳（约 525 MB），未观察到随图片数持续增长；`detect_batch` 使用生成器逐张产出，不累积解码图像和输出张量。

## 可视化示例

运行实验时会生成本地可视化图片（位于忽略目录，不提交 Git）：

- `datasets/wildtrack_experiments/visualizations/C2_00000325_detection.png`
- `datasets/wildtrack_experiments/visualizations/C5_00000895_detection.png`
- `datasets/wildtrack_experiments/visualizations/C6_00000935_detection.png`

也可以使用检测引擎的 `examples/visualize_detection.py` 为任意图片生成检测框可视化（见 [检测引擎 README](../../README.md)）；引擎默认不保存绘制图片。


## 参数网格与微调实验（2026-12-23）

为回应“检测人像不够精确”的问题，补充了参数扫描与微调实验，两个脚本均从 `packages/detection-engine` 目录执行：

```bash
# 1) 扫描 imgsz、iou 与置信度阈值，输出 wildtrack_param_sweep*.json
.venv/bin/python experiments/wildtrack/sweep_params.py

# 可选：对比 yolov8s / yolov8m（需先下载权重到 weights/ 并追加 --weights 参数）
.venv/bin/python experiments/wildtrack/sweep_params.py   --weights weights/yolov8s.pt --imgsz 640 960 --iou 0.45 0.55   --output experiments/wildtrack/results/wildtrack_param_sweep_yolov8s.json

# 2) WILDTRACK 标注框微调实验（21 张训练、9 张验证，CPU 12 epochs）
.venv/bin/python experiments/wildtrack/fine_tune_wildtrack.py --epochs 12
```

结果文件（仓库内已提交）：

- `results/wildtrack_param_sweep.json`（yolov8n）：`imgsz=640, iou=0.45` 下 `conf=0.40` P=0.5526 R=0.5036 F1=0.5270 MAE=5.37；`conf=0.35` P=0.5280 R=0.5204 F1=0.5242 MAE=5.53、计数偏差由 -1.23 改善为 -0.20；`imgsz=960, conf=0.45` Recall 提升到 0.5516 但 MAE 6.10、推理耗时约 2 倍；
- `results/wildtrack_param_sweep_yolov8s.json`：`imgsz=640, iou=0.55, conf=0.45` F1=0.5310、Recall=0.5348、MAE=5.73、平均推理约 75 ms；`imgsz=960` 平均约 174 ms；
- `results/wildtrack_param_sweep_yolov8m.json`：`imgsz=640, conf=0.35` F1=0.5153、MAE=7.77、平均约 189 ms，未优于小模型；
- `results/wildtrack_finetune_results.json`：21 张训练图 12 epochs 后验证集预测置信度塌缩（`conf>=0.25` 零检出），未优于预训练基线，因此**不采用微调权重作为默认模型**；脚本保留供扩大标注数据后复用。

综合结论：基准权重采用 `confidence=0.35`（提高召回、改善计数偏差，推理耗时不变），其余保持 `iou=0.45, imgsz=640`；更大模型或更高分辨率带来的收益不足以抵消延迟增加，未改变基准权重与输入尺寸。

## 改进微调实验（v2，2026-12-23，已采用）

针对第一轮微调失败（21 张训练图导致置信度塌缩），第二轮脚本默认行为已改为：

- 从本地完整归档抽取训练帧（默认 48 帧×C2/C5/C6 = 144 张，一半密集帧、一半均匀抽样），验证固定为 10 个演示帧×3 视角 = 30 张；
- 可见框先裁剪到 1920×1080 再归一化，过滤无效/过小框；
- 冻结 backbone（`freeze=10`）、AdamW `lr0=0.0008`、余弦学习率、`mosaic=0.0`、`scale=0.3`、`batch=8`、18 epochs、CPU。

```bash
# 复现第二轮微调（约 7 分钟 CPU）并输出前后对比 JSON
.venv/bin/python experiments/wildtrack/fine_tune_wildtrack.py   --train-frame-count 48 --epochs 18 --batch 8 --freeze 10 --lr0 0.0008 --mosaic 0.0
```

结果 `results/wildtrack_finetune_v2_results.json`（30 张验证图）：

| 配置 | conf | Precision | Recall | F1 | 人数 MAE | c6 Recall | c6 MAE |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 基线 yolov8n | 0.35 | 0.5328 | 0.5252 | 0.5290 | 5.53 | 0.388 | 8.50 |
| 微调 yolov8n | 0.15 | 0.6923 | 0.7122 | 0.7021 | 2.73 | 0.685 | 4.50 |
| **微调 yolov8n** | **0.20** | **0.7849** | **0.6739** | **0.7252** | **3.03** | **0.626** | **4.30** |
| 微调 yolov8n | 0.25 | 0.8313 | 0.6379 | 0.7218 | 3.57 | 0.571 | 5.80 |

微调权重保存在本地忽略目录 `packages/detection-engine/weights/crowdlens_wildtrack_dense.pt`（不提交 Git）；Server 检测到该文件时自动优先使用并把默认置信度设为 0.20（`CROWDLENS_YOLO_WEIGHTS`/`CROWDLENS_YOLO_CONFIDENCE` 可覆盖）。微调后 30 张演示数据的融合复测：人数 MAE 由 4.2 改善到 3.2，位置召回率由 0.7879 提升到 0.8549，但位置精确率由 0.9513 降至 0.8018、定位误差由 0.31 m 增至 0.48 m，符合密集优先、牺牲部分精确率的取舍。
