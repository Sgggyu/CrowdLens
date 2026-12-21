# Phase 2.3 — Storage & Integration 交付与 Review Gate 3 报告

更新时间：2026-12-21
状态：**WAITING_FOR_REVIEW**（阶段二第 2.3 小阶段已交付，等待项目负责人人工审核；Phase 3 未启动）

## 实施范围

本阶段将 Phase 1 采集传输、Phase 2.1 SQLite 数据库与 Phase 2.2 独立检测引擎接入正式 CrowdLens Server：

- FastAPI 正式 Server 工程与业务 API；
- MinIO 原图对象存储接入（私有 Bucket、对象 Key 规则、分块校验与 SHA-256）；
- `POST /api/v1/captures` 正式上传接口（复用 CapturePacket V1 契约，Android 只需改上传地址）；
- 原图元数据与单图检测结果持久化到 SQLite（7 张既有表，无新增迁移）；
- 场景、逻辑相机、标定、采集会话的增删改查接口，以及图片、批次、检测结果查询；
- 上传后同步自动检测（服务层固定推理参数，不对外暴露参数覆盖）+ 显式重试接口；
- Vue Studio Demo（检测框渲染 + 数据库写入记录展示）；
- 业务接口文档与启动说明。

未实施：真实手机真机联调（按要求仅提供测试环境，由项目负责人自行验证）；Redis 异步队列；融合/密度/告警；Phase 3 多视角融合；登录鉴权与 HTTPS。

## 文件清单

### Server（`apps/server/`）

| 文件 | 说明 |
| --- | --- |
| `config.py` | 扩展 MinIO、上传限制、自动检测、权重路径等环境变量配置 |
| `main.py` | FastAPI 应用入口、生命周期（数据库检查/Bucket 初始化）、CORS、统一错误处理、Studio 静态挂载 |
| `storage/base.py` | 对象存储访问接口与异常定义 |
| `storage/minio_storage.py` | MinIO 客户端封装：Bucket、上传、分块读取、存在性、删除、预签名 URL |
| `repository/*.py` | 场景、相机、标定、会话、批次、图片、检测结果的数据访问 |
| `service/errors.py` | 业务异常与快捷构造 |
| `service/presenters.py` | ORM 到 API 响应字典的序列化 |
| `service/scene_service.py` | 场景增删改查与引用保护 |
| `service/camera_service.py` | 逻辑相机增删改查与引用保护 |
| `service/calibration_service.py` | 标定版本新增、激活切换、说明更新与引用保护 |
| `service/session_service.py` | 采集会话增删改查与生命周期 |
| `service/capture_validation.py` | CapturePacket V1 Schema 校验、标识符检查、JPEG 流式校验与 SHA-256 |
| `service/capture_service.py` | 会话/批次兼容性处理、MinIO/SQLite 写入、幂等/冲突、补偿删除、批次完成状态 |
| `service/capture_query_service.py` | 图片分页与详情查询 |
| `service/batch_service.py` | 同步批次列表/详情与完整性计算 |
| `service/detection_service.py` | 检测引擎懒加载、默认配置检测、结果复用与持久化、结果查询 |
| `api/dependencies.py` | 请求级数据库会话与应用级存储/检测服务依赖注入 |
| `api/schemas/*.py` | 场景、相机、标定、会话请求校验模型 |
| `api/*_routes.py` | 场景、相机/标定、会话/批次、图片采集、检测、健康检查路由 |
| `scripts/verify_phase23_simulator.py` | 从 Simulator 拉取 10 批次 30 张图上传并验证的联调脚本 |
| `requirements.txt` / `pyproject.toml` | 补充 FastAPI、Uvicorn、MinIO、jsonschema、Pillow、torch CPU、ultralytics 等依赖 |
| `tests/api_support.py`、`tests/fake_storage.py`、`tests/test_api_crud.py`、`tests/test_api_capture_and_detection.py` | 管理 CRUD、上传/冲突/校验、存储失败、检测失败与结果复用等接口测试 |

### 其他

| 文件 | 说明 |
| --- | --- |
| `infra/minio/compose.yaml` | Docker Compose MinIO 配置（固定镜像版本） |
| `infra/minio/start-local.sh` | 无 Docker 环境本地启动 MinIO 脚本 |
| `infra/minio/README.md` | MinIO 版本、来源、许可、SHA-256 与启动说明 |
| `apps/studio/` | Vue 3 + Vite 轻量演示界面（检测画面与数据写入日志） |
| `docs/api/server-api.md` | 业务接口文档（业务流程、接口列表、请求响应示例、错误码） |
| `REVIEW.md`、根 `README.md`、`apps/server/README.md`、`AGENTS.md` | 状态、启动命令与文档同步 |

## 核心设计

### 1. 分层结构

```text
API Layer (FastAPI routes)
  → Service Layer (业务编排: CRUD / 上传 / 查询 / 检测)
    → Database Repository (SQLAlchemy)
    → Object Storage Repository (MinIO)
    → Detection Engine Adapter (packages/detection-engine)
```

### 2. 上传与一致性

1. 校验 `CapturePacket V1` JSON Schema（复用 `packages/contracts/capture.schema.json`）与路径安全标识符；
2. 使用 `UploadFile` 分块读取到临时文件（默认上限 20 MB / 4000 万像素），同步计算 SHA-256，Pillow 校验 JPEG 内容与实际尺寸；
3. 校验场景、逻辑相机、标定引用归属及会话/批次兼容性；缺失会话/批次按明确规则自动创建；
4. 原图写入 MinIO，Object Key 固定为 `raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg`，不重复压缩、不存 BLOB、不使用 Base64；
5. 写入 `photo` 并刷新 `capture_batch` 完成状态；
6. MinIO 失败不落库返回 503；SQLite 失败补偿删除刚写入对象；只有两者都成功才返回 accepted；
7. `capture_id` 幂等：内容相同返回 `duplicate: true`，内容或关键元数据不同返回 409；同批次同视角冲突返回 409。

### 3. 单图检测接入

- `DetectionService` 懒加载 `DetectionEngine`（默认权重 `packages/detection-engine/weights/yolov8n.pt`）；
- 推理参数固定在服务层默认 `InferenceConfig`（`confidence=0.40`、`iou=0.45`、`imgsz=640`、`max_det=300`、`device=cpu`），API 不接收覆盖参数；
- 同一 `capture_id + model_version + config_hash` 复用已有结果，不重复推理；
- 推理失败返回明确错误，不写 0 人结果，不删除已持久化原图；
- `CROWDLENS_AUTO_DETECT=true`（默认）时上传成功后同步触发检测，响应附带 `detection_status` 与 `detection`；也可调用 `POST /api/v1/captures/{capture_id}/detections` 重试。

### 4. 会话/批次自动创建策略

- 场景与逻辑相机必须预先注册；
- 会话不存在时自动创建（继承 packet 场景与来源，`expected_camera_ids=[camera_id]`）；
- 已有会话要求场景、来源一致且相机在预期视角中；
- 批次不存在时自动创建（`sequence` 取 packet）；已有批次要求 `sequence` 一致；
- Edge 默认 `SESSION_001` 与 Simulator 预置 `SESSION_WILDTRACK` 均可直接上传。

### 5. MinIO 选型与许可说明

- 本机无 Docker，`dl.min.io` 当前提供的 AIStor 二进制无许可证会拒绝全部 S3 操作，因此采用 AGPLv3 社区构建 `DEVELOPMENT.2025-10-15T17-29-55Z`（对应官方标签 `RELEASE.2025-10-15T17-29-55Z`），SHA-256 校验通过；
- 同时提供 `infra/minio/compose.yaml` 供 Docker 环境使用；
- Server 通过 `minio` Python SDK 访问，Bucket 私有、启动自动创建。

## 学习指南

- **FastAPI 请求级 Session**：`api/dependencies.py` 的 `get_database_session` 为每个请求创建并关闭 SQLAlchemy Session；
- **MinIO 对象存储**：Bucket 类似顶层命名空间，Object Key 是对象路径；`put_object` 需要长度或分块，读取流必须在 `finally` 中 `close()` 与 `release_conn()`；
- **流式校验**：上传文件分块读取时增量更新 SHA-256，避免一次性把大图读进内存；
- **最小一致性**：SQLite 与 MinIO 无共享事务，先写对象后写库，库失败则补偿删除；不确定异常保留原图并返回失败状态而不是虚假成功；
- **依赖注入替换测试**：测试通过 `create_app(storage=MemoryObjectStorage, detection_service=...)` 注入内存存储和假引擎，使接口测试不依赖真实外部服务。

## 自动化测试结果

执行：

```bash
cd apps/server
.venv/bin/python -m pytest tests -q
```

结果：**27 passed**（原有 19 项数据库测试 + 新增 8 项接口测试），1 条 starlette TestClient 弃用警告。

覆盖内容：场景/相机/标定/会话 CRUD 与引用保护；上传成功、幂等重复、capture_id 冲突、同批次同视角冲突、元数据尺寸不匹配、非法 JSON、未知场景、会话自动创建、批次完整性；图片查询、原图回读、预签名 URL；自动检测与结果复用、按模型版本/config_hash 过滤；MinIO 写入失败不落库；检测失败保留原图。

## 30 张图片完整链路验证（本地实测）

执行环境：Ubuntu 24.04、Intel i5-13500H（CPU 推理，无 GPU）、Python 3.12.3、FastAPI 0.115.12、SQLAlchemy 2.1.10、MinIO 社区版 DEVELOPMENT.2025-10-15T17-29-55Z、torch 2.16.0+cpu、ultralytics 8.4.99、yolov8n.pt（SHA-256 `31e20dde...715f2ef95`）。

联调方式：启动 MinIO（9000）、Server（8001）、Simulator（8000，已载入 WILDTRACK C2/C5/C6 各 10 帧 = 10 个同步批次 30 张 1920×1080 图），执行：

```bash
apps/server/.venv/bin/python apps/server/scripts/verify_phase23_simulator.py \
  http://127.0.0.1:8000 http://127.0.0.1:8003 SESSION_WILDTRACK
```

（为同时采集初始内存，验证使用独立库 `apps/server/data/verify_phase23.db` 与端口 8003，流程与 8001 完全一致。）

结果（详细 JSON 保存于本地忽略文件 `apps/server/data/phase23_verification.json`）：

| 项目 | 结果 |
| --- | --- |
| 联调批次 / 图片 | 10 批 / 30 张（C2、C5、C6 各 10 张） |
| 上传接受 | 30 / 30 `accepted=true` |
| 上传 SHA-256 一致 | 30 / 30 |
| 自动检测成功 | 30 / 30（`detection_status=ok`） |
| 数据库 `photo` 记录 | 30 条（独立验证库；默认库同样 30 条） |
| 数据库 `detection_result` 记录 | 30 条 |
| 批次完成 | 10 个批次 `complete=true`（另 1 个为初始化脚本预置示例批次 `BATCH_00000000` pending） |
| MinIO 中 30 张原图回读 SHA-256 | 30 / 30 与数据库一致 |
| 图片、检测结果、批次查询接口 | 全部可查询，结果与上传一致 |
| 重复检测复用 | 同模型同配置返回 `reused=true`，不重复推理 |
| Server / MinIO 重启后持久化 | 重启后数据库记录与 MinIO 原图仍可查询和下载，SHA-256 一致 |

说明：真实手机拍照上传项按要求未直接用真机执行，已提供测试环境（MinIO + Server + 接口文档 + Studio）；需由项目负责人用手机 Edge 验证后在 Review 中确认。

## 性能与内存实测

测试对象：30 张 1920×1080 WILDTRACK JPEG，CPU 推理，自动检测开启。

| 指标 | 实测结果 |
| --- | --- |
| HTTP 上传端到端往返（含自动检测，稳态，除首张） | 平均 **59.91 ms**（49.0–72.01 ms） |
| HTTP 上传端到端往返（含首张冷启动） | 平均 143.18 ms；首张最大 **2558.0 ms**（含模型加载约 0.6 s + 首次推理 909.17 ms） |
| MinIO 写入耗时（Server 日志 30 次） | 平均 **9.22 ms**（4.5–13.4 ms） |
| 图片校验 + SHA-256 + 临时文件 | 与上传接口处理整体耗时合并，未单独打点（30 张全流程正常） |
| `photo` SQLite 写入耗时（含批次更新，30 次） | 平均 **3.65 ms**（1.7–5.4 ms） |
| YOLO 推理耗时（稳态，29 张） | 平均 **30.27 ms**（28.10–36.93 ms）；首次 909.17 ms |
| `detection_result` SQLite 写入耗时（30 次） | 平均 **2.80 ms**（1.5–6.6 ms） |
| Server 进程 RSS（启动后未加载模型） | 78.8 MB |
| Server 进程 RSS（30 张上传检测后） | 513.18 MB，峰值 **516.95 MB** |
| 检测模型加载后进程内存（单独验证） | 约 371 MB RSS（加载前 78.75 MB） |
| MinIO 服务内存 | **未采集**：当前沙箱以 PID namespace 隔离，无法读取 MinIO 进程 RSS，未用估算值替代 |

整体链路：上传 → 校验 → MinIO 写入 → SQLite 写入 → 自动检测 → 检测结果写入在稳态下约几十毫秒级；首次请求需承担模型加载与首帧推理。

## 已知问题与限制

- 无鉴权、CORS 开放、MinIO 默认口令，仅限局域网实验；
- 未使用 Redis 队列，检测为上传后同步执行；模型加载/推理会阻塞当前上传请求（其他请求由线程池处理）；
- 相同 `model_version + config_hash` 结果复用，Phase 2.3 不通过 API 提供不同推理配置产生多结果的能力（供 Phase 3 内部扩展）；
- 批次完成状态在写入图片时刷新；缺失视角、迟到修订、补传与崩溃恢复留待 Phase 5；
- 预置示例批次 `BATCH_00000000` 仍为 pending，属于初始化脚本数据，不影响实际联调批次；
- 真实手机拍照上传验收项待项目负责人使用测试环境验证；
- 当前 WILDTRACK 本地仅解压 10 帧 × C2/C5/C6（30 张）用于联调，完整 401 帧待需要时再从本地归档提取。

## Phase 3 接入说明

- 后续多视角融合可直接读取既有 `capture_session`、`capture_batch`、`photo`、`detection_result` 表与 MinIO 原图，无需修改上传契约；
- `GET /api/v1/sessions/{session_id}/batches/{batch_id}` 已提供同批次三视角完整性与图片列表，可作为融合批次组装输入；
- `DetectionService` 采用服务层固定配置，后续若需实验不同推理配置可在服务层内部扩展，不影响对外契约；
- `capture_batch` 完成状态、`expected_camera_ids` 与批次预期视角覆盖字段已预留，供 Phase 3/5 使用。

## Review 状态

**WAITING_FOR_REVIEW**（Phase 2.3 Storage & Integration 已交付，等待项目负责人人工审核；Phase 3 不得启动）
