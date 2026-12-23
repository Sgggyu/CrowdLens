# Phase 3 — 多视角融合与密度分析 交付记录

更新时间：2026-12-23
状态：**已实现并完成本地真实链路验证**（Phase 3 与 Phase 4 一并在本次交付中推进，不再拆分小阶段人工 Review Gate）

## 1. 实施范围

- 独立算法包 `packages/fusion-engine/`（`crowdlens-fusion-engine` / `crowdlens_fusion`）：不依赖 FastAPI、SQLite、MinIO、MQTT、YOLO 权重或数据集目录。
  - 标定：由 K/R/t 推导地面单应矩阵（支持 cm→m 单位换算）、直接提供 H、四点求解 H、图像像素→地面投影；
  - 检测框脚点投影与场景边界/置信度过滤；
  - 跨视角匈牙利匹配去重（同一相机不合并、无传递误合并、输入顺序无关、支持任意 N≥1）；
  - 归一化高斯核密度网格（边界截断后归一化，保证 `sum(values)*cell_area ≈ person_count`）；
  - 覆盖掩码 `coverage_mask`、区域统计 `region_stats`、可选热力图 PNG 渲染。
- Server（`apps/server/`）：
  - Alembic 迁移 `0002_phase3_fusion`：`scene` 增加 `grid_resolution_m`/`regions`，`camera` 增加 `install_position`/`pose`/`fov_deg`/`visible_polygon`；新增 `fusion_result`、`alarm` 表；`density_grid` 评估后不单独建表，随 `fusion_result.density_grid` JSON 保存；
  - 融合服务 `FusionService`：从数据库读取场景/相机/标定/图片/检测结果，缺少检测时按服务层固定配置补检，调用融合引擎并持久化结果与告警；
  - 进程内后台任务队列 `TaskQueue`（`POST .../fusion` 返回 202 + `task_id`，`GET /api/v1/fusion/tasks/{task_id}` 查询状态）；批次完整且 `CROWDLENS_AUTO_FUSION=true` 时上传后自动提交融合任务；
  - 告警服务：`person_count > scene.alarm_threshold` 触发，`>= 1.5×阈值` 为 `critical`，否则 `warning`；支持确认与说明记录；
  - MQTT 轻量通知（`crowdlens/v1/scenes/{scene_id}/fusion`、`.../alarms`），Broker 不可用时不影响业务；
  - SSE 实时事件流 `/api/v1/events/stream`（`capture_received`、`fusion_created`、`alarm_created`）；
  - 新接口：融合任务提交/查询、融合结果列表/详情、告警列表/详情/确认、历史趋势 `GET /api/v1/analytics/trends`、四点求解单应矩阵 `POST /api/v1/calibrations/solve-homography`；
  - 场景/相机 PATCH 支持融合配置字段；相机响应增加 `active_calibration_id`。
- 检测参数调查与微调实验：
  - `packages/detection-engine/experiments/wildtrack/sweep_params.py`：在 WILDTRACK 30 张图上扫描 `imgsz`、`iou` 与置信度阈值；
  - `packages/detection-engine/experiments/wildtrack/fine_tune_wildtrack.py`：用 WILDTRACK 标注框转换 YOLO 标签进行微调实验；
  - Server 检测推理参数支持环境变量配置；基准权重默认置信度 0.35，检测到微调权重 `crowdlens_wildtrack_dense.pt` 时默认使用 0.20（偏向密集场景召回），API 仍不开放覆盖；微调权重与训练脚本见 §5.2。
- 阶段四（Vue Studio）见 `docs/stages/phase-04.md`。

## 2. 文件清单

| 区域 | 主要文件 |
| --- | --- |
| 融合算法包 | `packages/fusion-engine/pyproject.toml`、`README.md`、`src/crowdlens_fusion/{models,engine,errors}.py`、`calibration/homography.py`、`geometry/{projection,roi}.py`、`association/matcher.py`、`density/grid.py`、`visualization/heatmap.py`、`examples/synthetic_scene.py`、`tests/`（27 项测试） |
| 数据库 | `database/migrations/versions/0002_phase3_fusion.py`、`database/models/{scene,camera,fusion}.py`、`database/sql/schema.sql` |
| Server 业务 | `service/{fusion_service,alarm_service,analytics_service,task_queue,mqtt_publisher,event_bus}.py`、`repository/{fusion_repository,alarm_repository}.py` |
| Server 接口 | `api/{fusion_routes,alarm_routes}.py`、`api/{camera_routes,capture_routes,scene_routes,session_routes,dependencies}.py`、`api/schemas/*.py` |
| Server 入口与配置 | `main.py`、`config.py`、`service/detection_service.py` |
| 验证脚本 | `apps/server/scripts/verify_phase3_fusion.py` |
| 测试 | `apps/server/tests/test_api_fusion_and_alarms.py` 及原有测试（共 31 项通过） |
| 检测实验 | `packages/detection-engine/experiments/wildtrack/{sweep_params,fine_tune_wildtrack}.py`、`results/wildtrack_param_sweep*.json`、`results/wildtrack_finetune_results.json` |
| 文档 | `docs/api/server-api.md`、`docs/architecture/database-design.md`、`packages/fusion-engine/README.md` |

## 3. 自动化测试结果

执行（2026-12-23，本地实测）：

```bash
# 融合算法包测试
cd packages/fusion-engine
../../apps/server/.venv/bin/python -m pytest -q
# 结果：27 passed

# Server 测试（原有数据库/接口测试 + Phase 3 融合/告警/趋势/标定求解测试）
cd apps/server
.venv/bin/python -m pytest tests -q
# 结果：31 passed

# 模拟器测试（回归）
cd apps/simulator
.venv/bin/python -m pytest tests -q
# 结果：18 passed

# 检测引擎测试（使用检测包自身 venv，避免与 Server 依赖混用）
cd packages/detection-engine
.venv/bin/python -m pytest -q
# 结果：18 passed
```

Phase 3 新增测试覆盖：场景区域/网格与相机安装姿态/FOV/可见区域 PATCH 校验、相机 active_calibration_id、双视角同脚点去重、同相机相邻人员不合并、任意相机数量（融合包）、密度网格积分、覆盖掩码、区域统计、告警创建/级别/确认/重复确认、融合结果复用与强制重算、自动融合触发、无标定失败、四点求解单应矩阵正常与退化输入、历史趋势汇总、任务状态查询。

## 4. WILDTRACK 真实链路验证

链路：本地 MinIO（9000）+ Mosquitto（1883）+ Server（8001）+ 既有 10 个 WILDTRACK 同步批次（C2/C5/C6，1920×1080，共 30 张，已有检测结果与真实标定 `CAL_CAM_002_V1`/`CAL_CAM_005_V1`/`CAL_CAM_006_V1`）。

执行：

```bash
# 触发 10 个完整批次融合并与 WILDTRACK 标注位置对比
apps/server/.venv/bin/python apps/server/scripts/verify_phase3_fusion.py
```

实测结果（详细 JSON 保存在忽略文件 `apps/server/data/phase3_verification.json`）：

| 指标 | 结果 |
| --- | --- |
| 完整批次 / 融合成功 | 10 / 10 |
| 融合人数范围 | 10–30 人/批次 |
| 与标注位置匹配精确率（2 m 半径） | 0.9513 |
| 与标注位置匹配召回率 | 0.7879 |
| 平均定位误差 | 0.3128 m（中位数约 0.22 m） |
| 人数 MAE（相对 WILDTRACK 有效标注人数） | 4.2 人（偏少 -4.2，单图漏检导致） |
| 密度网格积分核对 | 10/10 满足 `sum(grid)*cell_area == person_count`（浮点误差 <1e-5） |
| 有效覆盖单元 | 1132 / 1728（约 65.5%，由三视角图像四角地面凸包与场景范围求交得到） |
| Server 融合耗时（含读库/补检测后算法） | 约 3–11 ms/批次（CPU，10 批次单次耗时见日志） |
| MQTT 通知 | 已收到 `crowdlens/v1/scenes/SCENE_ETH/fusion` 发布（QoS 1，Broker 日志确认） |
| 告警演示 | 场景阈值调为 20 后，强制重算生成 3 条告警（BATCH_00000895=28 warning、BATCH_00000910=27 warning、BATCH_00000935=30 critical） |

**2026-12-23 检测微调后的复测**：使用 §5.2 的微调权重（conf=0.20）重新对 30 张样例执行检测并重算 10 个批次融合，结果：融合人数 MAE **3.2**（原 4.2）、位置召回率 **0.8549**（原 0.7879）、位置精确率 **0.8018**（原 0.9513）、平均定位误差 **0.477 m**（原 0.3128 m）；密度积分 10/10 仍与融合人数一致；阈值 20 下产生 5 条告警（00000895=39、00000910=40、00000935=42 为 critical，00000785=26、00001560=25 为 warning）。微调偏向密集召回后精确率下降、定位误差略增，符合“密集优先、牺牲部分精确率”的取舍。详细结果见 `apps/server/data/phase3_verification_finetuned.json`（本地忽略）。

说明：WILDTRACK 标注位置来自 `annotations_positions` 的 `positionID`（`X=-3+0.025*(ID%480)`、`Y=-9+0.025*(ID//480)`），匹配半径 2 m 用于容忍标注网格离散化与脚点投影误差；融合融合人数低于标注人数主要来自单图 YOLO 漏检（见第 5 节），并非融合去重丢失。当前本地数据库已将 `SCENE_ETH` 阈值设为 20 并写入 3 条演示告警，可通过 Studio 告警页面查看与确认。

## 5. YOLO 识别精度调查与调整

### 5.1 参数网格扫描（WILDTRACK 30 张图，YOLOv8n）

脚本：`packages/detection-engine/experiments/wildtrack/sweep_params.py`
结果：`results/wildtrack_param_sweep.json`

| 权重 | imgsz | iou | conf | Precision | Recall | F1 | Count MAE | 平均推理 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| yolov8n | 640 | 0.45 | 0.40（原默认） | 0.5526 | 0.5036 | 0.5270 | 5.37 | ~30 |
| yolov8n | 640 | 0.45 | 0.35（新默认） | 0.5280 | 0.5204 | 0.5242 | 5.53 | ~30 |
| yolov8n | 640 | 0.45 | 0.30 | 0.5011 | 0.5372 | 0.5185 | 5.73 | ~30 |
| yolov8n | 960 | 0.55 | 0.45 | 0.5044 | 0.5516 | 0.5269 | 6.10 | ~68 |
| yolov8s | 640 | 0.55 | 0.45 | 0.5272 | 0.5348 | 0.5310 | 5.73 | ~75 |
| yolov8s | 960 | 0.55 | 0.50 | 0.5225 | 0.5564 | 0.5389 | 6.03 | ~174 |
| yolov8m | 640 | 0.55 | 0.35 | 0.4604 | 0.5851 | 0.5153 | 7.77 | ~189 |

结论：降低置信度到 0.35 可提高召回（+1.7 个百分点）并把计数偏差从 -1.23 改善到 -0.20，代价是 MAE 略增 0.17、F1 基本持平；`imgsz=960` 与 `yolov8s` 提升有限且推理耗时明显增加；`yolov8m` 在该数据集上反而更差。基准权重（未微调）采用 0.35；完成 WILDTRACK 微调后默认切换为微调权重与 0.20 置信度（见 §5.2），并支持环境变量 `CROWDLENS_YOLO_CONFIDENCE` 等按部署调整（API 不开放覆盖）。

### 5.2 微调实验

脚本：`packages/detection-engine/experiments/wildtrack/fine_tune_wildtrack.py`。

**第一轮快速实验（失败，保留记录）**：仅用 21 张训练图（7 帧×3 视角）全层微调 12 epochs（AdamW 自动 lr≈0.002）。结果存 `results/wildtrack_finetune_results.json`，验证集预测置信度整体塌缩（conf≥0.25 时 0 检出），未优于预训练基线，**未采用**。原因：数据量过小且同场景、WILDTRACK 部分标注框超出图像边界（7 条标签坐标越界，未裁剪）、全层微调学习率偏高、默认 mosaic/scale 对小目标不友好、评估只看 conf≥0.10。

**第二轮改进实验（采用）**：
- 训练数据：从本地完整归档抽取 48 个训练帧×C2/C5/C6 = 144 张图；其中一半优先选择场景人数最多的密集帧，另一半均匀抽样；验证集固定为 10 个演示帧×3 视角 = 30 张（与基线同口径）；
- 标签修正：读取可见框后裁剪到 1920×1080 再归一化，过滤无效/过小框；按帧划分训练/验证避免同帧泄漏；
- 训练策略：从 `yolov8n.pt` 起点，冻结 backbone（`freeze=10`）、AdamW `lr0=0.0008`、余弦学习率、`mosaic=0.0`、`scale=0.3`、`imgsz=640`、`batch=8`、18 epochs、CPU；验证集 30 张/417 个可见框；
- 结果：`results/wildtrack_finetune_v2_results.json`。在验证 30 张图片上：

| 配置 | conf | Precision | Recall | F1 | 人数 MAE | c6 Recall | c6 人数 MAE |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 基线 yolov8n | 0.35 | 0.5328 | 0.5252 | 0.5290 | 5.53 | 0.388 | 8.50 |
| 微调 yolov8n | 0.20（采用） | 0.7849 | 0.6739 | 0.7252 | 3.03 | 0.626 | 4.30 |
| 微调 yolov8n | 0.15 | 0.6923 | 0.7122 | 0.7021 | 2.73 | 0.685 | 4.50 |
| 微调 yolov8n | 0.25 | 0.8313 | 0.6379 | 0.7218 | 3.57 | 0.571 | 5.80 |

- 采用：微调权重复制到本地忽略文件 `packages/detection-engine/weights/crowdlens_wildtrack_dense.pt`（SHA-256 `13b3c6df89ad2a62a0849ac95a43a430608c957ddf8a1e262da79dbbf785ae33`，不提交 Git）；Server 在未设置 `CROWDLENS_YOLO_WEIGHTS` 且该文件存在时自动优先使用该权重，并将默认置信度设为更偏向密集召回的 0.20（否则回退基准 `yolov8n.pt` + 0.35）；`model_version` 由权重 SHA-256 决定，新检测结果与旧结果独立保存可追溯。微调后 30 张演示数据的融合复测指标见 §4。

## 6. 已知问题与限制

- 任务队列为 Server 进程内 `TaskQueue`（线程池），未引入 Redis；Server 重启后运行中任务丢失，已持久化的融合结果不受影响；单 Worker 串行执行融合任务。
- 多视角融合假定批次内各视角已同步对齐、标定有效；缺失视角、迟到修订、超时降级与质量评估留待 Phase 5。
- 覆盖掩码为图像四角投影凸包与场景范围求交的几何近似，未精确建模遮挡与相机可视边界；WILDTRACK 场景覆盖约 65.5%，未覆盖单元在 Studio 中以掩码提示。
- 畸变系数非零只记录警告，按已去畸变图像处理；当前 WILDTRACK 使用 intrinsic_zero 全零畸变，验证有效。
- 标定图像尺寸与上传图片尺寸不一致的视角会被跳过并记录 warning；若全部视角无效则融合失败。
- 真实手机 camera 模式仍上传 `calibration_id=null`，仅支持单图检测；真实多视角融合需要先完成手机相机标定并导入 Server（见 `docs/stages/phase-04.md` 应用层说明与后续 Phase 5 前准备）。
- 快速微调实验未取得正向收益；检测精度受 WILDTRACK 密集遮挡场景下 YOLOv8n 漏检限制（融合人数较标注偏少约 4 人/批次）。
- 当前服务无登录鉴权、CORS 开放、MQTT 匿名，仅用于受控局域网演示。

## 7. 下一阶段接口说明

- Phase 4 Studio 通过 REST + SSE 读取本阶段接口，页面与接口映射见 `docs/stages/phase-04.md` 与 `apps/studio/README.md`；
- Phase 5 可基于 `fusion_result` 增加 revision/迟到修订、批次超时截止与质量字段；`TaskQueue` 可替换为 Redis 队列而保持现有融合/告警 API 不变；
- 真实手机多视角接入需要补充：逻辑相机标定导入（K/R/t 或四点 H）、`source=camera` 且包含全部预期视角的同步会话与批次机制、Edge 侧 `calibration_id` 选择或服务端按相机 active 标定补全。
