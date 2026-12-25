# CrowdLens Server

CrowdLens 用于从多个角度观察同一场地的人群。Server 是系统的后端服务：接收手机或模拟端上传的图片与元数据，把原图保存到 MinIO、把图片和业务数据保存到 SQLite，自动执行单图行人检测；批次完整后自动进行多视角融合、密度网格与区域统计，按场景阈值生成告警，并通过 MQTT 与 SSE 推送轻量通知，同时提供场景、相机、标定、会话、融合结果、告警与历史趋势接口。

当前限制：融合任务使用进程内后台任务队列（未接入 Redis），检测仍在图片上传请求内同步执行；服务面向局域网演示，无登录鉴权、CORS 开放、MinIO 与 MQTT 使用默认无鉴权配置，不要暴露到公网。

## 首次准备（只做一次）

以下命令都在仓库根目录执行，要求 Python 3.11+ 与网络连接。

### 1. 安装依赖

```bash
# 创建 Server 虚拟环境并安装接口、MinIO、检测所需依赖
python3 -m venv apps/server/.venv
apps/server/.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  -r apps/server/requirements.txt
apps/server/.venv/bin/pip install --no-deps -e packages/detection-engine
```

`requirements.txt` 末尾包含 `-e ../../packages/fusion-engine`，会同时安装独立融合算法包；MQTT 客户端依赖为 `paho-mqtt`，数值计算依赖为 `scipy`。

如果 `python3 -m venv` 提示缺少 `ensurepip`，先安装系统包 `python3.12-venv`，或用已有虚拟环境的 pip 执行：

```bash
# 用已有虚拟环境的 pip 向 Server 虚拟环境安装依赖
<已有venv>/bin/pip --python apps/server/.venv/bin/python install \
  -i https://pypi.tuna.tsinghua.edu.cn/simple -r apps/server/requirements.txt
```

### 2. 准备检测权重

上传成功后的自动检测需要 `packages/detection-engine/weights/yolov8n.pt`，该文件不随仓库提交。

```bash
# 检查检测权重是否已存在
ls packages/detection-engine/weights/yolov8n.pt
```

提示文件不存在时执行：

```bash
# 从镜像下载 YOLOv8n 权重到检测包默认位置
mkdir -p packages/detection-engine/weights
curl -L --fail -o packages/detection-engine/weights/yolov8n.pt \
  https://hf-mirror.com/Ultralytics/YOLOv8/resolve/main/yolov8n.pt
```

权重缺失时图片仍可上传，但自动检测会失败并返回 `detection_unavailable`，不会写入 0 人结果。其他权重位置可通过环境变量 `CROWDLENS_YOLO_WEIGHTS` 指定。

### 3. 准备 MinIO

Server 启动前需要本机 `9000` 端口有可用的 MinIO，并创建私有 Bucket（默认 `crowdlens-raw`，Server 启动时自动创建）。本机没有 Docker 时按下面步骤准备本地二进制；完整说明与 Docker 方式见 [MinIO 运行说明](../../infra/minio/README.md)。

```bash
# 检查本地 MinIO 二进制是否已存在
ls -l infra/minio/bin/minio
```

文件不存在时执行：

```bash
# 下载 MinIO 社区版二进制并添加执行权限
mkdir -p infra/minio/bin
curl -L --fail -o infra/minio/bin/minio \
  https://github.com/golithus/minio-builds/releases/download/RELEASE.2025-10-15T17-29-55Z/minio-linux-amd64
chmod +x infra/minio/bin/minio
```

### 4. 初始化数据库

初始化脚本幂等，可以重复执行，已存在的数据保持不变。

```bash
# 建表并导入示例场景、逻辑相机、WILDTRACK 会话与真实标定
cd apps/server
.venv/bin/alembic upgrade head
.venv/bin/python database/scripts/init_test_data.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
cd ../..
```

标定导入默认读取 `datasets/wildtrack/Wildtrack_dataset/calibrations`，可用 `--calibration-dir` 指定其他目录；目录不存在或缺少文件会直接报错，不会伪造数据。

## 启动服务

以下两个终端都从仓库根目录开始，并保持运行。

### 终端 1：启动 MinIO

```bash
# 启动本地 MinIO，监听 9000 端口并保存上传原图
infra/minio/start-local.sh
```

看到终端输出 `API: http://...:9000` 后保持运行，打开终端 2。

### 终端 2：启动 Server

```bash
# 在 8001 端口启动后端接口服务，并托管构建好的 Studio 页面
apps/server/.venv/bin/uvicorn main:app --app-dir apps/server --host 0.0.0.0 --port 8001
```

看到 `Application startup complete` 和 `Uvicorn running on http://0.0.0.0:8001` 表示成功。如需 MQTT 融合/告警通知，另起终端启动本地 Broker（保持运行；不启动不影响接口与融合）：

```bash
# 启动 Mosquitto MQTT Broker（可选）
mosquitto -c infra/mosquitto/mosquitto.conf -v
```

随后确认：

- 接口文档 <http://localhost:8001/docs> 能打开；
- 健康检查接口 `/api/v1/health` 返回 `{"status":"ok","database":"ok","storage_bucket":"crowdlens-raw",...}`；
- 网页 Demo <http://localhost:8001/studio/>（需要先构建 `apps/studio`）页面右上角显示 `服务正常 · Bucket: crowdlens-raw`。

如果启动失败，先查看终端 2 的报错；如果健康检查中 MinIO 相关操作失败，先确认终端 1 的 MinIO 已监听 9000 端口。

### 替代启动方式：一个命令组启动 MinIO + Server

```bash
# 后台启动 MinIO 并在当前终端前台启动 Server，按 Ctrl+C 时一并停止 MinIO
infra/minio/start-local.sh > infra/minio/minio.log 2>&1 &
MINIO_PID=$!
trap 'kill "$MINIO_PID" 2>/dev/null' EXIT
apps/server/.venv/bin/uvicorn main:app --app-dir apps/server --host 0.0.0.0 --port 8001
```

Android Edge 接入正式 Server 时只需把上传地址改为 `http://<PC局域网IP>:8001/api/v1/captures`，不需要修改采集、元数据构造和上传代码。

## 接口与管理功能

- **接口文档（Swagger）**：<http://localhost:8001/docs>，可查看全部路径、请求体与响应结构并直接调试；
- **业务接口说明**：[docs/api/server-api.md](../../docs/api/server-api.md)，说明业务流程、字段、错误码与 curl 示例；
- 主要接口：
  - 上传：`POST /api/v1/captures`（multipart：`image` + CapturePacket V1 `metadata`）；
  - 查询：`GET /api/v1/captures`、`GET /api/v1/captures/{capture_id}`、`GET /api/v1/captures/{capture_id}/image`；
  - 检测：`POST /api/v1/captures/{capture_id}/detections` 触发或复用单图检测，`GET /api/v1/captures/{capture_id}/detections` 查询结果；
  - 管理：`/api/v1/scenes`、`/api/v1/cameras`、`/api/v1/cameras/{camera_id}/calibrations`、`/api/v1/calibrations/{calibration_id}`、`/api/v1/sessions` 的增删改查；
  - 批次：`GET /api/v1/sessions/{session_id}/batches`、`GET /api/v1/sessions/{session_id}/batches/{batch_id}` 与 `DELETE /api/v1/sessions/{session_id}/batches`（清理会话下全部批次及关联图片、检测、融合、告警与原图对象，可用 Studio 顶部「清理批次」按钮触发）；
  - 融合：`POST /api/v1/sessions/{session_id}/batches/{batch_id}/fusion` 提交后台任务，`GET /api/v1/fusion/tasks/{task_id}` 查询任务状态，`GET /api/v1/fusion/results` 与 `/fusion/results/{fusion_id}` 查询融合结果、密度网格与区域统计；
  - 告警与趋势：`GET /api/v1/alarms`、`POST /api/v1/alarms/{alarm_id}/acknowledge`、`GET /api/v1/analytics/trends`；
  - 标定辅助：`POST /api/v1/calibrations/solve-homography` 由四组对应点求解地面单应矩阵；
  - 实时事件：`GET /api/v1/events/stream`（SSE，推送上传、融合与告警轻量事件）；
  - 健康检查：`GET /api/v1/health`，返回数据库与对象存储状态以及进程内存占用。

查询服务当前状态：

```bash
# 检查后端、数据库与 MinIO Bucket 状态
curl http://localhost:8001/api/v1/health
```

## 测试与联调

以下命令从仓库根目录执行，运行前需先按「首次准备」安装依赖并初始化数据库。

```bash
# 运行 Server 自动化测试（数据库、接口、融合、告警、趋势与批次清理，预期 32 passed）
cd apps/server
.venv/bin/python -m pytest tests -q
cd ../..
```

从 Simulator 拉取 10 个同步批次共 30 张 WILDTRACK 图片，上传并自动检测。运行前需要 MinIO、Server 与 Simulator 都在运行（Simulator 启动与数据导入见 [Simulator README](../simulator/README.md)）：

```bash
# 执行 30 张图上传、自动检测与数据一致性校验脚本
apps/server/.venv/bin/python apps/server/scripts/verify_phase23_simulator.py
```

脚本会输出接受数量、SHA-256 一致性、检测结果数量与批次完整性，详细结果写入本地忽略文件 `apps/server/data/phase23_verification.json`。

批次完整并自动融合后，可以验证 WILDTRACK 10 个批次的融合结果并与标注对比（需要 MinIO、Server 运行且 30 张样例已入库）：

```bash
# 触发已知完整批次融合，核对密度积分与人数/定位误差（预期 10/10 成功）
apps/server/.venv/bin/python apps/server/scripts/verify_phase3_fusion.py
```

结果写入本地忽略文件 `apps/server/data/phase3_verification.json`。

## 配置（环境变量）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CROWDLENS_DATABASE_URL` | `sqlite:///apps/server/data/crowdlens.db` | SQLite 数据库文件地址 |
| `CROWDLENS_MINIO_ENDPOINT` | `127.0.0.1:9000` | MinIO S3 API 地址 |
| `CROWDLENS_MINIO_ACCESS_KEY` | `crowdlens` | MinIO 账号 |
| `CROWDLENS_MINIO_SECRET_KEY` | `crowdlens123456` | MinIO 密码 |
| `CROWDLENS_MINIO_BUCKET` | `crowdlens-raw` | 原图私有 Bucket，启动时自动创建 |
| `CROWDLENS_MINIO_SECURE` | `false` | MinIO 是否使用 HTTPS |
| `CROWDLENS_AUTO_DETECT` | `true` | 上传成功后是否立即自动检测 |
| `CROWDLENS_YOLO_WEIGHTS` | 检测到 `crowdlens_wildtrack_dense.pt` 时优先使用，否则 `yolov8n.pt` | 自定义 YOLO 权重位置 |
| `CROWDLENS_YOLO_CONFIDENCE` | 基准 `0.35`；微调权重 `0.20` | 检测置信度阈值（服务层固定配置，API 不覆盖） |
| `CROWDLENS_YOLO_IOU` | `0.45` | 检测 NMS IoU 阈值 |
| `CROWDLENS_YOLO_IMGSZ` | `640` | 检测推理输入尺寸 |
| `CROWDLENS_YOLO_MAX_DET` | `300` | 单图最大检测框数 |
| `CROWDLENS_YOLO_DEVICE` | `cpu` | 检测推理设备 |
| `CROWDLENS_AUTO_FUSION` | `true` | 批次完整后是否自动提交融合任务 |
| `CROWDLENS_MQTT_ENABLED` | `true` | 是否发布融合与告警 MQTT 通知 |
| `CROWDLENS_MQTT_HOST` | `127.0.0.1` | MQTT Broker 主机 |
| `CROWDLENS_MQTT_PORT` | `1883` | MQTT Broker 端口 |
| `CROWDLENS_MQTT_TOPIC_PREFIX` | `crowdlens/v1` | MQTT 主题前缀 |
| `CROWDLENS_UPLOAD_MAX_BYTES` | `20971520` | 单张图片最大字节数（20 MB） |

数据库连接由 `database/base.py` 统一创建，自动开启外键约束、WAL 与 `busy_timeout`。本地运行数据库与上传记录均保存在 `apps/server/data/`（不提交 Git）。

## 设计说明

### 分层结构

```text
apps/server/
├── main.py                  # FastAPI 入口与生命周期
├── config.py / time_utils.py
├── api/                     # API 层：路由、请求校验模型、依赖注入
├── repository/              # Repository 层：各表 SQLAlchemy 数据访问
├── service/                 # Service 层：业务编排与校验
├── database/                # 数据库层：ORM、Alembic 迁移、DDL、初始化脚本
├── storage/                 # 对象存储层：MinIO 实现
├── scripts/                 # 联调脚本
├── tests/
├── alembic.ini
└── data/                    # 本地运行数据（不提交 Git）
```

### 数据表职责（9 张）

| 表 | 存什么 |
| --- | --- |
| `scene` | 场景名称、尺寸（米）、人数告警阈值、网格分辨率与区域多边形 |
| `camera` | 逻辑视角（不绑定具体手机）、安装位置/姿态/FOV/可见区域 |
| `camera_calibration` | 每个视角的版本化标定参数 |
| `capture_session` | 一次采集会话及预期视角 |
| `capture_batch` | 同步批次及完成状态（上传自动创建/更新） |
| `photo` | 上传图片元数据、MinIO 对象 Key 与 SHA-256 |
| `detection_result` | 单图检测框、人数、模型版本与配置摘要 |
| `fusion_result` | 批次融合位置、密度网格、覆盖掩码、区域统计与元数据 |
| `alarm` | 超阈值告警、级别、阈值、人数与确认状态 |

完整字段、约束与 ER 图见 [数据库设计](../../docs/architecture/database-design.md)。

### 上传与存储策略

- 上传接口继续使用阶段一冻结的 CapturePacket V1 契约，不新增 Android 必须提供的字段；
- 上传流分块写入临时文件并同步计算 SHA-256，校验 JPEG 实际尺寸与元数据一致后，原图写入 MinIO 私有 Bucket；
- 对象 Key 固定为 `raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg`，数据库只保存对象 Key 与元数据，不存图片 BLOB；
- 场景与逻辑相机必须预先注册；会话不存在时自动创建，已有会话要求场景、来源一致且相机在预期视角中；批次不存在时自动创建并校验 `sequence`；
- 相同 `capture_id` 且内容一致时幂等返回 `duplicate: true`，内容不同返回 `409 capture_conflict`；同批次同视角已有图片返回 `409 batch_camera_conflict`；
- MinIO 写入失败不返回成功；SQLite 写入失败时补偿删除刚写入的 MinIO 对象。

### 单图检测策略

- 推理参数固定在服务层默认配置（当前 YOLOv8n `confidence=0.35`、`iou=0.45`、`imgsz=640` 等），API 不对外开放推理参数覆盖，可用上述环境变量调整；
- 同一 `capture_id + model_version + config_hash` 已有检测结果时直接复用，不重复推理；
- 检测失败保留已接收原图，不把失败写成 0 人；可调用 `POST /api/v1/captures/{capture_id}/detections` 重试；
- 完整业务与错误码见 [业务接口文档](../../docs/api/server-api.md)，阶段实测记录见 [Phase 2.3 报告](../../docs/stages/phase-02-3.md)。

## 常见问题

- 上传返回 `409 batch_camera_conflict`：同一会话、同一批次、同一逻辑相机已经存在一张图片（模拟循环发布回旧批次时会重复出现）。可点击 Studio 顶部「清理批次」或调用 `DELETE /api/v1/sessions/{session_id}/batches` 清理该会话的批次及关联记录后重新上传；不保留其他测试数据时也可停止服务后删除 `apps/server/data/crowdlens.db*` 与 `infra/minio/data/` 再重新初始化数据库；
- 自动检测返回 `detection_unavailable`：检查 `packages/detection-engine/weights/yolov8n.pt` 是否存在，或 `CROWDLENS_YOLO_WEIGHTS` 路径是否有效；
- 上传返回 `503 storage_unavailable`：检查 MinIO 是否已监听 9000 端口，以及默认账号密码与 Server 配置是否一致。

## 融合与告警策略

- 批次完整且 `CROWDLENS_AUTO_FUSION=true` 时，上传接口在图片落库并检测后自动提交后台融合任务；也可通过 `POST /api/v1/sessions/{session_id}/batches/{batch_id}/fusion` 手动提交或强制重算；
- 融合输入来自批次的照片、最新单图检测结果、标定与场景/相机配置；缺少检测结果时后台任务会按固定检测配置补检；
- 同一配置摘要复用已有融合结果（`reused=true`）；标定或场景配置变化会生成新的 `config_hash` 并保存新结果；`force=true` 覆盖同一配置记录；
- 告警规则：`person_count > scene.alarm_threshold` 时创建告警，`>= 1.5 × 阈值` 为 `critical`，否则 `warning`；同一融合结果最多一条告警；
- 融合完成后向 MQTT 发布 `crowdlens/v1/scenes/{scene_id}/fusion` 与（有告警时）`crowdlens/v1/scenes/{scene_id}/alarms`，并通过 SSE `/api/v1/events/stream` 广播事件；Broker 不可用只记录告警日志，不阻塞业务。

## 已知限制

- 仅局域网演示：接口无登录鉴权、CORS 开放、MinIO/MQTT 使用默认无鉴权配置，不要暴露公网；
- 融合任务队列为进程内 `TaskQueue` 单 Worker 串行执行，未接入 Redis；Server 重启后运行中任务状态丢失，已持久化融合结果仍在；
- 自动检测在上传请求内同步执行；真实手机拍照当前无标定，只能做单图检测；
- 阶段五的迟到修订、缺失视角降级、设备心跳与故障注入尚未实现。

## 技术栈

Python 3.11+、FastAPI、SQLAlchemy 2、Alembic、SQLite 3、MinIO、YOLOv8n（Ultralytics）、NumPy、OpenCV、Pillow。
