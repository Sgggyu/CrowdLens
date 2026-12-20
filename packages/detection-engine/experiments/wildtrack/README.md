# WILDTRACK YOLOv8n 检测实验

本实验使用官方 WILDTRACK 数据集中 C2、C5、C6 三个视角的真实 PNG 帧与逐视角标注，评估 YOLOv8n COCO pretrained 人体检测的人数误差、框匹配指标、耗时与内存。

## 数据准备

官方归档 `datasets/Wildtrack_dataset_full.zip` 含全部 400 帧标注与 7 视角图像；本实验提取 10 个代表帧的 C2/C5/C6 图像（共 30 张）和全部 400 帧标注到 `datasets/wildtrack/Wildtrack_dataset/`（被 Git 忽略）。归档缺少 Zip64 记录，提取脚本会尝试修正 4GB 偏移：

```bash
cd packages/detection-engine
.venv/bin/python experiments/wildtrack/prepare_wildtrack_samples.py
```

所选帧：`150, 170, 325, 350, 785, 895, 910, 935, 1560, 1820`，包含低密度、高密度、小目标与相互重叠场景。统计（仅统计 `xmin/ymin >= 0` 且 `xmax > xmin`、`ymax > ymin` 的可见人员，不可见标注 `-1` 被排除）：

- 30 张图片，可见真实框 417 个，不可见标注 279 个；
- 每图可见人数范围 3–38，均值 13.9；c2：4–15（均值 10.4），c5：3–17（均值 9.4），c6：12–38（均值 21.9）；
- 标注框高度最小 98 px、P10 114.6 px、中位数 231 px；低于 120 px 的有 62 个；与同图其他真实框 IoU>0.1 的真实框有 156 个，覆盖小目标和重叠/遮挡场景（标注文件无独立遮挡标志，此处用框重叠作为拥挤度代理）。

## 运行实验

```bash
cd packages/detection-engine
.venv/bin/python experiments/wildtrack/run_wildtrack_experiment.py \
  --visualize-dir ../../datasets/wildtrack_experiments/visualizations
```

完整结果写入 `experiments/wildtrack/results/wildtrack_yolov8n_results.json`。

## 环境与模型

- 硬件：13th Gen Intel(R) Core(TM) i5-13500H，16 逻辑核心，15.6 GiB 内存，无可用 GPU（`torch.cuda.is_available() == False`）。
- 软件：Python 3.12.3，torch 2.16.0+cpu，torchvision 0.29.2+cpu，ultralytics 8.4.99（AGPL-3.0），numpy 2.5.5，opencv-python 5.1.0.95（cv2 5.1.0）。
- 权重：`weights/yolov8n.pt`，6,534,387 字节，SHA-256 `31e20dde3def09e2cf938c7be6fe23d9150bbbe503982af13345706515f2ef95`，来源 `https://hf-mirror.com/Ultralytics/YOLOv8/resolve/main/yolov8n.pt`（HuggingFace `Ultralytics/YOLOv8`）。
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

- `frame 935 / c6`：真实 38，预测 13，漏检 26、误检 1，人数误差 -25；密集远距离小目标大量漏检。
- `frame 910 / c6`：真实 34，预测 13，漏检 22、误检 1，误差 -21。
- `frame 895 / c6`：真实 29，预测 13，漏检 19、误检 3，误差 -16。
- 低密度视角存在误检：如 `frame 170 / c5`、`frame 325 / c5` 在较低阈值下出现较多误检，置信度提高到 0.40 后误检显著减少。

结论：YOLOv8n 在 WILDTRACK 单视角低/中密度视角上有一定可用性，但高密度视角 c6 的召回率明显偏低（0.365）；提高置信度可减少误检、降低 MAE，但会牺牲召回。选取 `confidence=0.40` 兼顾 F1（最高 0.527）与人数 MAE（最低 5.37）。单图检测精度不等同于最终多视角融合系统的验收精度。

## 性能与内存结果

基准测试复用同一 Engine 引擎（默认配置），30 张 1920×1080 图片，流式逐张读取：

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

## 可视化示例（本地生成，不提交 Git）

运行实验时已生成本地可视化图片：

- `datasets/wildtrack_experiments/visualizations/C2_00000325_detection.png`
- `datasets/wildtrack_experiments/visualizations/C5_00000895_detection.png`
- `datasets/wildtrack_experiments/visualizations/C6_00000935_detection.png`

也可单独运行 `examples/visualize_detection.py` 生成指定图片的检测框可视化；可视化属于独立 Demo，引擎默认不保存绘制图片。
