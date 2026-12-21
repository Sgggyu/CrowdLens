# CrowdLens Server

## 这是什么

CrowdLens 是一个「多视角人群监测系统」：手机拍到不同角度的画面后上传图片，后台识别照片里的人、估算人数与密度，最后在网页上展示。

**Server 是整个系统的后台**，在 Phase 2.3 之后已经可以启动并对外提供接口：

- **接收上传**：`POST /api/v1/captures` 接收 Android App 上传的图片与 CapturePacket V1 元数据；
- **存储**：原图写入 MinIO 私有 Bucket，元数据写入 SQLite；
- **单图检测**：服务层自动调用 YOLOv8n 检测并保存检测框与人数结果；
- **业务管理 API**：场景、逻辑相机、标定、采集会话的增删改查，以及图片、批次、检测结果查询；
- **演示界面**：配合 `apps/studio/` 的 Vue Demo 查看检测框与数据库写入记录。

## 目录结构（按层划分）

```text
apps/server/
├── main.py                  # FastAPI 入口
├── config.py / time_utils.py
├── api/                     # API 层: 路由、请求模型、依赖注入
├── repository/              # Repository 层: 各表 SQLAlchemy 数据访问
├── service/                 # Service 层: 业务编排
├── database/                # 数据库层: ORM、Alembic 迁移、DDL、初始化脚本
├── storage/                 # 对象存储层: MinIO 实现
├── scripts/                 # 联调脚本
├── tests/
├── alembic.ini
└── data/                    # 本地运行数据（不提交 Git）
```

> 接口说明见 [业务接口文档](../../docs/api/server-api.md)，设计细节见 [数据库设计](../../docs/architecture/database-design.md)，阶段记录见 [Phase 2.3 报告](../../docs/stages/phase-02-3.md)。

## 快速启动

要求 Python 3.11+，在仓库根目录执行。

**1. 首次安装依赖**

```bash
python3 -m venv apps/server/.venv
apps/server/.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  -r apps/server/requirements.txt
apps/server/.venv/bin/pip install --no-deps -e packages/detection-engine
```

> 若 `python3 -m venv` 提示缺少 `ensurepip`，先安装 `python3.12-venv`，或用已有虚拟环境的 pip：`<已有venv>/bin/pip --python apps/server/.venv/bin/python install ...`。检测权重默认读取 `packages/detection-engine/weights/yolov8n.pt`，可用 `CROWDLENS_YOLO_WEIGHTS` 指定其他路径。

**2. 初始化数据库（幂等，可重复运行）**

```bash
cd apps/server
.venv/bin/alembic upgrade head
.venv/bin/python database/scripts/init_test_data.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
cd ../..
```

**3. 启动 MinIO 与 Server（两个终端，或一条命令组）**

```bash
# 终端 1：启动 MinIO（本机无 Docker 时使用本地二进制，首次下载见 infra/minio/README.md）
infra/minio/start-local.sh

# 终端 2：启动 Server（监听 8001）
apps/server/.venv/bin/uvicorn main:app --app-dir apps/server --host 0.0.0.0 --port 8001
```

一条命令同时启动（前台运行，`Ctrl+C` 一并停止 MinIO）：

```bash
infra/minio/start-local.sh > infra/minio/minio.log 2>&1 &
MINIO_PID=$!
trap 'kill "$MINIO_PID" 2>/dev/null' EXIT
apps/server/.venv/bin/uvicorn main:app --app-dir apps/server --host 0.0.0.0 --port 8001
```

启动后：

- 接口文档（Swagger）：<http://localhost:8001/docs>
- 业务接口说明：[docs/api/server-api.md](../../docs/api/server-api.md)
- Vue Studio Demo：<http://localhost:8001/studio/>（需先构建 `apps/studio`，见该目录 README）
- 健康检查：`curl http://localhost:8001/api/v1/health`

Android Edge 切换到正式 Server 时只需把上传地址改为 `http://<PC局域网IP>:8001/api/v1/captures`。

## 配置（环境变量）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CROWDLENS_DATABASE_URL` | `sqlite:///apps/server/data/crowdlens.db` | SQLite 数据库文件 |
| `CROWDLENS_MINIO_ENDPOINT` | `127.0.0.1:9000` | MinIO S3 API 地址 |
| `CROWDLENS_MINIO_ACCESS_KEY` | `crowdlens` | MinIO 账号 |
| `CROWDLENS_MINIO_SECRET_KEY` | `crowdlens123456` | MinIO 密码 |
| `CROWDLENS_MINIO_BUCKET` | `crowdlens-raw` | 原图私有 Bucket（启动时自动创建） |
| `CROWDLENS_MINIO_SECURE` | `false` | MinIO 是否使用 HTTPS |
| `CROWDLENS_AUTO_DETECT` | `true` | 上传成功后是否立即自动检测 |
| `CROWDLENS_YOLO_WEIGHTS` | 包内默认权重 | 指定 YOLO 权重路径 |
| `CROWDLENS_UPLOAD_MAX_BYTES` | `20971520` | 单张图片最大字节数（20 MB） |

数据库连接自动开启外键约束、WAL 与 busy_timeout。本地运行数据在 `apps/server/data/`（不提交 Git）。

## 数据表（7 张）

| 表 | 存什么 |
| --- | --- |
| `scene` | 场景名称、尺寸（米）、人数告警阈值 |
| `camera` | 逻辑视角（不绑定具体手机） |
| `camera_calibration` | 每个视角的版本化标定参数 |
| `capture_session` | 一次采集会话 |
| `capture_batch` | 同步批次（上传自动创建/更新完成状态） |
| `photo` | 上传图片元数据、MinIO 对象 key 与 SHA-256 |
| `detection_result` | 单图检测框、人数、模型版本与配置摘要 |

管理接口覆盖场景、相机、标定、会话的增删改查；完整字段、请求响应示例与错误码见 [业务接口文档](../../docs/api/server-api.md)。

## 测试与联调

```bash
cd apps/server
.venv/bin/python -m pytest tests -q
```

从 Simulator 拉取 10 个同步批次共 30 张 WILDTRACK 图片并上传到 Server 与检测（需先启动 MinIO、Server、Simulator）：

```bash
apps/server/.venv/bin/python apps/server/scripts/verify_phase23_simulator.py
```

## 已知限制

- 当前为局域网演示：接口无登录鉴权、CORS 开放、MinIO 使用默认口令，不要暴露公网。
- 暂不实现 Redis 异步队列，检测采用上传后同步触发 + 显式重试接口。
- 真实手机拍照上传项需要项目负责人使用测试环境验证，当前未用真实手机执行。
- 融合结果、密度网格与告警表留到后续阶段。

## 技术栈

Python 3.11+、FastAPI、SQLAlchemy 2、Alembic、SQLite 3、MinIO、YOLOv8n（Ultralytics）、NumPy、OpenCV、Pillow。
