# CrowdLens 阶段状态与 Review 入口（Phase 2 + Phase 3 + Phase 4）

更新时间：2026-12-23

本文件是项目负责人查看阶段状态的统一入口。2026-12-23 项目负责人决定不再逐小阶段人工 Review，直接推进完成阶段三、四；原 Gate 1/2/3 记录保留在下方作为历史。详细报告：

- `docs/stages/phase-02-1.md`（Review Gate 1 完整报告）
- `docs/stages/phase-02-2.md`（Review Gate 2 完整报告）
- `docs/stages/phase-02-3.md`（Review Gate 3 完整报告）
- `docs/stages/phase-03.md`（Phase 3 多视角融合与密度分析交付记录）
- `docs/stages/phase-04.md`（Phase 4 Vue Studio 交付记录）
- `docs/api/server-api.md`（Phase 2.3 业务接口文档）
- `docs/architecture/database-design.md`（数据库设计、ER 图、字段字典、CapturePacket V1 映射）
- `apps/server/README.md`（Server 启动、MinIO、API 与测试）
- `apps/studio/README.md`（Vue Studio Demo）
- `infra/minio/README.md`（MinIO 版本、许可与启动）
- `packages/detection-engine/README.md`（检测引擎依赖、权重、接口、DB 映射）

## 当前状态

| 阶段 | 状态 | 说明 |
| --- | --- | --- |
| Phase 2.1 Database Design | **APPROVED** | 项目负责人 2026-12-21 确认 Review 通过；七张表/ORM/Alembic/SQLite 迁移/标定导入/19 测试通过 |
| Phase 2.2 Detection Engine | **APPROVED** | 项目负责人 2026-12-21 确认 Review 通过；独立 YOLOv8n 检测包/30 张 WILDTRACK 实验/18 测试通过 |
| Phase 2.3 Storage & Integration | **DELIVERED** | FastAPI 正式 Server、MinIO 原图存储、上传/查询/管理 CRUD、自动单图检测、Vue Studio Demo、业务接口文档；原 27 测试已扩展为 31 测试通过 |
| Phase 3 Multi-View Fusion | **DELIVERED** | 独立融合算法包（27 测试）、Server 融合/告警/趋势/SSE/MQTT 接口（31 测试）、WILDTRACK 10 批次融合验证（人数 MAE 4.2、定位平均误差 0.31 m、密度积分一致）、检测参数扫描与微调实验 |
| Phase 4 Vue Application | **DELIVERED** | Vue 3 + TypeScript + ECharts Studio 七页面（总览、多视角监控、场景与标定、俯视热力图、历史分析、告警管理、设备管理），构建与无头浏览器交互验证通过 |
| Phase 5 Resilience / Phase 6 Report | **NOT_STARTED** | 脆性鲁棒性（迟到、缺失视角、心跳、故障注入、Redis 队列）与最终报告待后续推进 |

## Review Gate 3 — Storage & Integration（Phase 2.3）

### 交付内容

- Server 正式 API：`POST /api/v1/captures`（multipart `image` + CapturePacket V1 `metadata`）、图片/批次/检测结果查询、原图读取与预签名 URL；
- 管理 CRUD：场景、逻辑相机、标定（版本与激活切换）、采集会话；批次由上传自动创建/更新；
- MinIO 原图存储：私有 Bucket、对象 Key `raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg`、分块校验 SHA-256、失败补偿删除；
- 单图检测接入：服务层固定推理配置、上传后自动检测、结果幂等复用、检测失败保留原图；
- Vue Studio Demo：`apps/studio/`，展示检测框渲染与 `photo` / `detection_result` / `capture_batch` 写入记录；
- 启动与文档：根 README 与 `apps/server/README.md` 启动命令、`docs/api/server-api.md`、`infra/minio/` 本地/Docker 启动说明。

### 关键验证证据

- 自动化测试：`cd apps/server && .venv/bin/python -m pytest tests -q` → **27 passed**；
- 30 张完整链路：Simulator 10 个同步批次 × C2/C5/C6 30 张图上传 → MinIO + SQLite + 自动检测，30/30 接受、SHA-256 一致、30 条检测结果；10 个批次 complete；MinIO/Server 重启后数据仍可用；
- 实测性能（CPU，1920×1080）：稳态上传端到端平均 59.91 ms、MinIO 写入平均 9.22 ms、photo SQLite 写入 3.65 ms、YOLO 稳态推理 30.27 ms、detection_result 写入 2.80 ms；Server 峰值 RSS 516.95 MB；
- 真实手机拍照上传项按项目负责人要求仅提供测试环境，待其本人验证。

### 快速体验命令

```bash
# 终端 1：MinIO
infra/minio/start-local.sh

# 终端 2：Server
apps/server/.venv/bin/uvicorn main:app --app-dir apps/server --host 0.0.0.0 --port 8001

# 浏览器：接口文档与 Studio Demo（需先构建 apps/studio）
# http://localhost:8001/docs
# http://localhost:8001/studio/
```

详细实测数据与文件清单见 `docs/stages/phase-02-3.md`。

## Review Gate 1 — Database Design（Phase 2.1）

### 交付内容

- SQLite 3 正式化（SQLAlchemy + Alembic；连接开启外键/WAL/busy_timeout），同步更新 `AGENTS.md` 与 `apps/server/Prompt.md`。
- 七张表：`scene`、`camera`、`camera_calibration`、`capture_session`、`capture_batch`、`photo`、`detection_result`；取消 `device` 与 `scene_region`；Server 只管理逻辑相机。
- `apps/server/`：ORM 模型、Alembic 迁移 `0001_initial_schema`、`sql/schema.sql` DDL 快照、初始化脚本、真实 WILDTRACK 标定导入脚本、19 个测试。
- `labs/database/`：sqlite3 / SQLAlchemy / Alembic 三个独立学习 Demo（Prompt 第 15 节 MinIO/FastAPI/Redis Demo 按要求跳过）。
- 文档：`docs/architecture/database-design.md`、`docs/stages/phase-02-1.md`。

### 关键验证证据

- 测试：`cd apps/server && .venv/bin/python -m pytest tests -q` → **19 passed in 1.46s**。
- 真实初始化/导入：生成 `SCENE_ETH`、`CAM_002/005/006`、`SESSION_WILDTRACK`、示例批次；真实导入 `CAL_CAM_002_V1`、`CAL_CAM_005_V1`、`CAL_CAM_006_V1`，重复运行新增 0、跳过 3。
- 标定来源映射：c2→CVLab2，c5→IDIAP1，c6→IDIAP2；使用 `intrinsic_zero` + `extrinsic`；WILDTRACK 世界坐标原生单位 cm，与 CrowdLens 米制坐标关系为除以 100；图像 1920×1080 PNG，Simulator 转 JPEG 无旋转/裁剪/缩放。

### 快速复核命令（Gate 1）

```bash
# 1. 运行数据库测试（预期 19 passed）
cd apps/server
.venv/bin/python -m pytest tests -q

# 2. 在独立临时库验证迁移、初始化与真实标定导入
rm -f /tmp/crowdlens_review.db /tmp/crowdlens_review.db-wal /tmp/crowdlens_review.db-shm
export CROWDLENS_DATABASE_URL="sqlite:////tmp/crowdlens_review.db"
.venv/bin/alembic upgrade head
.venv/bin/alembic current
.venv/bin/python database/scripts/init_test_data.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py

# 3. 查看表与标定记录
.venv/bin/python - <<'EOF'
import sqlite3
connection = sqlite3.connect("/tmp/crowdlens_review.db")
connection.execute("PRAGMA foreign_keys = ON")
print([row[0] for row in connection.execute(
    "SELECT name FROM sqlite_master WHERE type='table' "
    "AND name NOT LIKE 'sqlite_%' ORDER BY name")])
print(connection.execute(
    "SELECT calibration_id, camera_id, version, source, coordinate_unit, is_active "
    "FROM camera_calibration ORDER BY calibration_id").fetchall())
EOF

# 4. 学习 Demo（可选）
cd ../..
python3 labs/database/demo_a_sqlite3/demo_sqlite3.py
apps/server/.venv/bin/python labs/database/demo_b_sqlalchemy/demo_sqlalchemy.py
cd labs/database/demo_c_alembic && rm -f /tmp/crowdlens_lab_alembic.db
../../../apps/server/.venv/bin/alembic upgrade head
../../../apps/server/.venv/bin/alembic downgrade -1
```

预期：`0001_initial_schema (head)`；首次初始化 `新增 scene=1 camera=3 session=1 batch=1`；首次标定 `新增 3`，第二次 `新增 0，跳过已存在 3`；三张标定 `coordinate_unit=cm`、`is_active=1`；Demo A/B/C 输出与各自 README 一致。

## Review Gate 2 — Detection Engine（Phase 2.2）

### 交付内容

- 独立算法包 `packages/detection-engine/`（不依赖 FastAPI/SQLite/MinIO/Redis/Android/MQTT），YOLOv8n COCO `person` 类基线，输出原图像素坐标 xyxy 人体框。
- 接口 `DetectionEngine.detect(image, context) -> DetectionResult`，模型权重单次加载复用 + 互斥锁串行并发；生成器批量接口；`model_version` 含权重 SHA-256；`config_hash` 为确定性配置哈希。
- 单图 Demo、流式批量 Demo、检测框可视化 Demo、标准化 DetectionResult JSON 示例（`examples/detection_result.example.json`）。
- WILDTRACK 30 张（C2/C5/C6 × 10 帧）实验：6 组 confidence 对比、MAE/Precision/Recall/F1、失败样本、性能与内存、可视化本地输出。
- 18 个自动化测试全部通过。

### 关键验证证据

- 测试：`cd packages/detection-engine && .venv/bin/python -m pytest tests -q` → **18 passed in 3.09s**。
- 权重：`weights/yolov8n.pt`，6,534,387 字节，SHA-256 `31e20dde3def09e2cf938c7be6fe23d9150bbbe503982af13345706515f2ef95`（从 `hf-mirror.com/Ultralytics/YOLOv8` 获取，不提交 Git）。
- 默认配置：`confidence=0.40`、`iou=0.45`、`imgsz=640`、`max_det=300`、`classes=[0]`、`device=cpu`（依据实验 MAE 与 F1 最优选定）。
- 默认阈值实测（30 张，417 个可见 GT 框；不可见标注 279 个已排除）：Precision 0.5526，Recall 0.5036，F1 0.5270，人数 MAE 5.3667，偏差 -1.23。
- 性能/内存：冷启动 630.55 ms；首次推理 799.75 ms；稳定推理均值 29.79 ms/张；批量 30 张 1798.07 ms；峰值 RSS 526.46 MB，批量预热后 RSS 稳定在约 525 MB。
- 可视化示例（本地、不提交）：`datasets/wildtrack_experiments/visualizations/C2_00000325_detection.png`、`C5_00000895_detection.png`、`C6_00000935_detection.png`。

### 快速复核命令（Gate 2）

```bash
# 1. 运行检测引擎测试（预期 18 passed）
cd packages/detection-engine
.venv/bin/python -m pytest tests -q

# 2. 单图检测 Demo
.venv/bin/python examples/detect_single.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C2/00000325.png \
  --capture-id 550e8400-e29b-41d4-a716-446655440000 --camera-id CAM_002

# 3. 批量 Demo
.venv/bin/python examples/detect_batch.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C5 --limit 3

# 4. 可视化 Demo
.venv/bin/python examples/visualize_detection.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C5/00000895.png \
  --camera-id CAM_005 --output /tmp/crowdlens_detection.png

# 5. 复跑实验（可选，约 30 秒）
.venv/bin/python experiments/wildtrack/run_wildtrack_experiment.py \
  --visualize-dir ../../datasets/wildtrack_experiments/visualizations
```

预期：单图 JSON 含 `image_size 1920×1080`、`boxes`、`person_count`、`model_version`、`inference_config`、`config_hash`、`inference_ms`；批量 Demo 输出逐张人数与汇总；实验脚本打印 6 组 confidence 指标并写回 `experiments/wildtrack/results/wildtrack_yolov8n_results.json`。

## 主要风险与待确认点

1. **SQLite 并发限制**：单写者模型，当前仅 WAL + busy_timeout；Phase 2.3/3 引入异步 Worker 后需控制事务长度并复测并发写。
2. **标定文件依赖**：`datasets/` 不入 Git；WILDTRACK 官方归档缺少 Zip64，标准 unzip 可能报偏移警告；本机已提取标定/实验样本，其他环境需按 README 提取真实文件，脚本缺失时会明确失败。
3. **检测精度限制**：YOLOv8n 在 WILDTRACK 高密度视角 c6 召回偏低（默认阈值 0.365），远距离小目标漏检明显；低阈值 c5 误检较多；默认 0.40 是 MAE/F1 折中，不能等同于最终多视角融合精度。
4. **模型许可**：Ultralytics/YOLOv8n 为 AGPL-3.0，后续分发/网络服务需评估许可义务；权重不提交 Git。
5. **未验证项**：GPU 推理、YOLOv8s 对比、全量 400 帧实验、真实 Android 联调、Phase 2.3 集成均尚未执行。
6. **待确认**：请项目负责人确认 SQLite 正式方案、数据库设计与标定导入结果（Gate 1），以及检测引擎默认配置、实验结论与权重获取方式（Gate 2）。

## 后续建议

- 两个 Gate 审核通过后再进入 Phase 2.3 Storage & Integration：实现 FastAPI 上传/查询接口、MinIO 持久化、将 DetectionEngine 接入上传流程并写入 `detection_result`，完成 10 组 30 张真实链路与真实手机未标定拍照联调。
- 在此之前不启动 Phase 2.3 或 Phase 3。


## Phase 3 + Phase 4 交付摘要（2026-12-23）

- **Phase 3 算法包**：`packages/fusion-engine/`（`crowdlens_fusion`），支持 K/R/t 或 H 标定投影、匈牙利跨视角去重、归一化高斯密度网格、覆盖掩码与区域统计；27 项测试通过；
- **Server 扩展**：迁移 `0002_phase3_fusion`、`fusion_result`/`alarm` 表、后台 `TaskQueue`、融合/告警/趋势/SSE 接口、MQTT 融合与告警通知、四点求解单应矩阵、相机与场景融合配置字段；31 项测试通过；
- **真实链路验证**：WILDTRACK 10 个同步批次 30 张图（C2/C5/C6 真实标定）全部融合成功；与标注位置对比位置精确率 0.9513、召回率 0.7879、平均定位误差 0.3128 m、人数 MAE 4.2；10/10 密度网格积分与融合人数一致；详见 `docs/stages/phase-03.md`；
- **检测调优**：参数扫描与微调实验见 `docs/stages/phase-03.md` §5；默认置信度由 0.40 调整为 0.35，支持环境变量覆盖，不通过 API 暴露参数；微调实验未取得正向收益，未采用；
- **Phase 4 Studio**：`apps/studio/` 七个页面、SSE 实时刷新与断线轮询回退、图片 Blob 生命周期管理、ECharts 热力图与趋势图；`npm run build` 成功，无头 Chrome 验证七个页面与告警确认/触发融合交互，无 Console 错误；详见 `docs/stages/phase-04.md`；
- **当前验证证据**：Server 31 passed、Fusion 27 passed、Detection 18 passed、Simulator 18 passed；WILDTRACK 融合报告 `apps/server/data/phase3_verification.json` 与 Studio 截图在本机忽略目录 `apps/server/data/`（不提交 Git）。
