# CrowdLens — 项目架构与分阶段开发指南

> **用途**：作为项目根目录的 `AGENTS.md`，供开发 Agent 与组员共同遵循。本文定义总体架构、阶段顺序、工程边界、交付物和验收标准，不代表功能已经实现。
>
> **项目名称**：CrowdLens — An IoT-Based Multi-View Crowd Monitoring and Density Analysis System（基于物联网的多视角人群监测与密度分析系统）。
>
> **开发策略**：阶段 1–4 优先打通理想条件下的完整链路；阶段 5 集中处理网络异常、时序一致性与鲁棒性；阶段 6 输出报告。不得为了未来的扩展功能阻塞当前阶段。

## 1. 总体架构

沿用开题报告的五段式逻辑架构：感知层 → 传输层 → 存储层 → 算法层 → 应用层。基础设施横向支撑各层。逻辑层不等同于独立微服务；前期优先采用单后端加独立算法包的形式。

```text
CrowdLens
│
├── 01. Perception Layer                 感知层
│   ├── CrowdLens Simulator              PC 数据传输管理平台
│   │   ├── Dataset Manager              多视角图像管理
│   │   ├── Device / Camera Mapping       手机与逻辑视角绑定
│   │   ├── Playback & Scheduler          定时采集模拟
│   │   ├── HTTP Image Service            图像及元数据下发
│   │   ├── MQTT Test Interface           MQTT 通信及图像测试
│   │   ├── Upload Test Receiver          手机回传验证
│   │   └── Fault Injector                故障注入 [阶段 5]
│   └── CrowdLens Edge                    Android Demo App
│       ├── Simulation Mode              局域网获取并转发数据
│       ├── Camera Mode                  Camera API 真实拍照
│       ├── Metadata Builder             JSON 元数据封装
│       ├── HTTP / MQTT Client            数据传输与协议测试
│       └── Local Cache & Retry           本地补传 [阶段 5]
│
├── 02. Transport Layer                  传输层
│   ├── HTTP Ingestion API               图像与 JSON 正式接入
│   ├── MQTT Messaging                   状态、命令及结果通知
│   ├── Async Task Queue                 批量异步推理 [阶段 3]
│   ├── Batch Assembly                   理想批次组装
│   └── Resilient Batch Synchronizer     容错同步 [阶段 5]
│       ├── Event Time Alignment         采集时间对齐
│       ├── Timeout / Late Data          超时及迟到修订
│       ├── Idempotency / Deduplication  幂等与重复上传处理
│       └── Device Heartbeat             心跳与离线判定
│
├── 03. Storage Layer                    存储层
│   ├── SQLite                           结构化记录、配置、索引
│   ├── MinIO                            原图、结果图等对象
│   ├── Redis                            异步队列及临时状态
│   └── Configuration Repository         场景、摄像头与标定版本
│
├── 04. Analytics Layer                  算法层（核心）
│   ├── Detection Engine                 YOLO 人体检测与计数
│   ├── Calibration Engine               标定参数导入与验证
│   ├── CrowdLens Fusion Engine          独立的 N 视角融合库
│   │   ├── Coordinate Projection        图像到地面坐标投影
│   │   ├── Visibility Analysis          有效视野与覆盖计算
│   │   ├── Spatial Association          跨视角关联与去重
│   │   ├── Density Estimation           网格密度与热力图
│   │   └── Degraded Fusion              降级融合 [阶段 5]
│   ├── Regional Analytics               区域人数与密度
│   ├── Temporal Analytics               时序趋势
│   ├── Alarm Engine                     阈值告警
│   └── Quality Engine                   完整性与质量评估 [阶段 5]
│
├── 05. Application Layer                应用层
│   ├── REST API / Realtime Gateway      查询及实时推送
│   └── CrowdLens Studio                 Vue 管理平台
│       ├── Dashboard                    总览
│       ├── Camera Monitoring            多视角监控与检测框
│       ├── Scene / Calibration Editor   场景与标定配置
│       ├── BEV Heatmap                   俯视空间热力图
│       ├── Historical Analytics         历史趋势与批次回放
│       ├── Alarm Management             告警与阈值配置
│       └── Network Diagnostics          网络诊断 [阶段 5]
│
└── Infrastructure                       横向支撑
    ├── Docker Compose                   依赖服务部署
    ├── Configuration / Logging           配置与日志
    ├── Automated Testing                测试与验收
    └── Documentation                    文档与最终报告
```

### 1.1 实际数据流

```mermaid
flowchart TD
    DS[公开多视角数据集] --> SIM[PC Simulator]
    SIM -->|局域网 HTTP / MQTT 控制| EDGE[Android Edge × 3]
    CAM[手机真实 Camera API] --> EDGE
    EDGE -->|阶段 1：HTTP / MQTT 测试| TEST[Simulator 测试接收端]
    EDGE -->|阶段 2 起：HTTP multipart| API[Server 接入 API]
    API --> OBJ[MinIO 原图]
    API --> DB[(SQLite 元数据)]
    API --> Q[Redis 任务队列]
    OBJ --> DET[Detection Engine]
    Q --> DET
    DET --> BATCH[Batch Assembly]
    CFG[场景及摄像头标定] --> FUSION[Fusion Engine]
    BATCH --> FUSION
    DET --> DB
    FUSION --> DB
    FUSION --> OBJ
    FUSION --> ALARM[Alarm Engine]
    ALARM --> DB
    ALARM --> MQ[MQTT Broker]
    DB --> QUERY[查询 API]
    OBJ --> QUERY
    QUERY --> WEB[Vue Studio]
    MQ --> GW[实时消息网关]
    GW --> WEB
```

阶段 1 的测试接收端与阶段 2 的正式 Server 是不同的逻辑角色，可运行在同一台 PC 上。原图先存储，检测及融合结果在计算后入库。上图为最终目标数据流，不要求阶段 1 同时实现全部节点。

### 1.2 技术栈与软件交付物

| 组件 | 推荐技术 | 目录 | 首次交付阶段 |
| --- | --- | --- | --- |
| CrowdLens Simulator | Python、FastAPI、轻量 Web 控制台 | `apps/simulator/` | 1 |
| CrowdLens Edge | Android、Kotlin、CameraX、OkHttp、MQTT 客户端 | `apps/edge/` | 1 |
| CrowdLens Server | Python、FastAPI、SQLAlchemy、SQLite（WAL、外键约束）、Alembic、MinIO、MQTT | `apps/server/` | 2 |
| Detection Engine | Ultralytics YOLOv8n、OpenCV、NumPy | `packages/detection-engine/` | 2 |
| Fusion Engine | Python、NumPy、OpenCV、SciPy | `packages/fusion-engine/` | 3 |
| CrowdLens Studio | Vue 3、Vite、TypeScript、ECharts | `apps/studio/` | 4 |
| Infrastructure | Docker Compose、Mosquitto、Redis | `infra/` | 按阶段启用 |

数据库已在 2026-12-19 由项目负责人确认从 MySQL 8.4 LTS 调整为 SQLite 3（SQLAlchemy + Alembic，连接必须开启 `PRAGMA foreign_keys=ON`，使用 WAL 与 busy_timeout），以降低组内开发与验收环境门槛；原 MySQL/InnoDB、PyMySQL、MySQL Docker Compose 要求作废，正式数据库验收使用真实 SQLite 文件。Redis、MQTT Broker 等依赖在对应阶段按需启用，不要求第一阶段部署全部基础设施。具体客户端库版本由实现阶段确认并锁定。Android UI 可采用 Jetpack Compose；Simulator 控制台可采用简单 Web UI，避免提前建设完整的 Studio。

### 1.3 项目目录（目标结构，按需创建）

```text
crowdlens/
├── AGENTS.md
├── 代码风格约束.md              强制代码风格规范
├── README.md
├── apps/
│   ├── simulator/
│   ├── edge/
│   ├── server/
│   └── studio/
├── packages/
│   ├── contracts/                 JSON Schema、示例、协议说明
│   ├── detection-engine/
│   └── fusion-engine/
├── datasets/                      本地数据集；大文件不提交 Git
├── labs/                          独立学习实验，与正式业务代码隔离
├── configs/                       示例配置；真实密钥不提交 Git
├── infra/                         Compose、Broker、部署配置
├── tests/                         跨组件测试与验收脚本
└── docs/
    ├── architecture/
    ├── api/
    ├── stages/                    阶段交付、实测结果、遗留问题
    └── report/
```

## 2. 阶段计划与开发原则

| 阶段 | 核心任务 | 阶段退出条件 |
| --- | --- | --- |
| 1 | 数据感知层 | PC 与 Android 双向通信，两种采集模式及 HTTP/MQTT 测试通过 |
| 2 | 数据持久化与单图检测（2.1 数据库设计 → 2.2 Detection Engine → 2.3 Storage & Integration，逐小阶段人工 Review Gate） | 七张核心表与迁移、独立检测引擎、正式上传/存储/查询与真实终端联调通过 |
| 3 | 多视角融合与密度分析（Detection Engine 已在 2.2 交付） | 独立融合算法库可输入 N 视角数据，输出可验证的空间热力图 |
| 4 | Vue 应用层 | 从采集到检测、融合、趋势与告警的理想端到端演示 |
| 5 | 鲁棒性与工程优化 | 网络故障、迟到、乱序、缺失视角等测试通过 |
| 6 | 报告与最终交付 | 可复现的代码、报告、测试记录及演示资料 |

Agent 必须遵循以下原则：

- 当前阶段优先；除最小必要接口与数据字段外，不提前实现下一阶段功能。
- 前四阶段假定设备在线、配置有效、图像完整、采集同步；仍须做基本输入校验、错误返回与可重复测试。不得把会破坏当前验收的缺陷推迟到阶段 5。
- 优先复用已完成模块及真实接口，禁止用不可替换的 Mock 假装完成真实链路。Mock 只能用于明确标注的单元测试或早期联调。
- 每阶段先阅读现有代码、契约与上阶段记录，提出本阶段最小实施计划，再修改代码；不擅自更换已确认技术栈、改动已冻结契约或重写其他组件。
- 每阶段结束更新 `README.md` 及 `docs/stages/phase-0N.md`：完成项、启动方式、测试命令、实际结果、已知问题、未完成项与下一阶段接口。测试失败或未运行必须如实记录。
- 不将凭据、真实人像数据、大型模型权重或整个数据集直接提交 Git；提供配置模板、数据获取说明与必要的合规测试样例。

### 2.1 代码风格约束（强制）

所有代码生成、修改、重构和审查必须同时遵守根目录的 `代码风格约束.md`，该规范与本文件同等强制；若与通用软件工程最佳实践冲突，以 `代码风格约束.md` 为准。语言、框架或接口兼容性确实无法满足某项规则时，须在交付说明中写明具体原因。

核心要求：

- 命名：按目标语言使用对应格式（Python 用 snake_case；Java/Kotlin 的方法和局部变量用 lowerCamelCase、类用 PascalCase、常量用 UPPER_SNAKE_CASE；TypeScript 遵循项目现有约定）；业务方法使用 `动词 + 名词 + [介词 + 名词2]`，选择简单常用动词，禁止省略核心业务对象或使用模糊命名。
- 注释：类注释只写职责；方法注释只写功能和必要接口契约；代码块注释写当前局部业务逻辑并放在对应代码块前；禁止在上层注释提前展开局部实现细节或跨层级重复描述；默认使用简洁中文注释。
- 代码组织：方法内按真实业务逻辑划分代码块，块间用空行分隔，每个独立业务逻辑块有前置注释，不按语法结构机械分块。
- 方法拆分：局部逻辑默认留在当前方法中，仅在存在复用、独立职责、复杂实现或独立测试等实际收益时拆分，禁止为了缩短方法而机械拆分。
- 实现方式：优先直接、常规、可读的实现，不引入无实际需求的抽象、设计模式、工具类、配置机制或新依赖，不盲目使用高级语法。
- 需求范围：只实现当前明确需求，最小必要修改，不擅自扩大改动范围，不将风格修改与业务修改混在一起。
- 交付检查：交付前必须按 `代码风格约束.md` 第 10 节逐项检查实际代码或 Diff，发现违规必须修正后再交付，禁止仅输出形式化的自检通过声明。

## 3. Phase 1 — 数据感知层（Perception）

### 3.1 目标与范围

交付一个 PC 数据传输管理平台与一个 Android Demo App。两者在同一局域网内通信，验证真实手机能够接收模拟图像、进行实际拍照，并携带 JSON 元数据回传。此阶段不接入正式 SQLite/MinIO，不做人群识别，不做三视角融合，不建设最终管理看板。

### 3.2 PC 数据传输管理平台：CrowdLens Simulator

- 导入本地图像目录，按逻辑摄像头与同步帧组织数据；支持至少三个视角。Simulator 维护可增删的视角条目列表，数量不设上限；每条条目配置 `camera_id`、名称、`device_id`、图片目录及可选的 `session_id`、`scene_id`、`calibration_id`，不需要额外 manifest 文件，按所有视角共有的同名源帧组批。阶段 1 样例图像数据来源为 WILDTRACK 公开数据集（<https://www.epfl.ch/labs/cvlab/data/data-wildtrack/>），使用 c2、c5、c6 三个视角（对应压缩包 `Image_subsets/C2`、`C5`、`C6` 下的同步 PNG 帧）；压缩包直接解压到本地 `datasets/wildtrack/`（不提交 Git），或通过页面导入目录，由 Simulator 保留源帧编号与视角映射。WILDTRACK 不提供逐帧绝对时间戳：`source_timestamp` 置空，`captured_at` 使用 Simulator 发布事件时间，不得将帧编号伪造为绝对时间。WILDTRACK 源帧为 1920×1080 PNG（已去畸变），Simulator 在导入或下发时转换为 JPEG 以满足上传契约，并保留源帧编号；元数据 `image` 按实际输出填写尺寸与格式。
- 配置发布间隔（提供手动输入）、自动发布帧开关、当前帧、单步/上一帧/下一帧发送；由 PC 统一推进批次，不能让每部手机各自推进帧序号。
- 配置设备 ID 与逻辑摄像头 ID 的动态绑定；展示设备连接、当前批次、下发与回传记录。
- 提供局域网 HTTP 接口：手机获取对应批次的 JPEG 与 CapturePacket V1 JSON；手机上传测试图像与元数据，multipart 契约与阶段 2 正式上传一致。
- 提供 MQTT Broker 连接配置、设备状态主题订阅、批次命令主题发布与消息日志；阶段 1 图片只通过 HTTP 上传，MQTT 不传输图像。推荐 Mosquitto 作为本地 Broker。
- HTTP 测试接收端可将回传文件与 JSON 保存到本地测试目录，并记录字节数、接收时间与 SHA-256 供一致性验证。

图像下发第一版使用手机 Pull 模式：PC 定时发布当前批次，手机轮询领取；也可由 MQTT 通知新批次，再通过 HTTP 下载。两者均属于 PC 与手机的双向通信，不要求手机开放 HTTP 服务端口。

### 3.3 Android Demo App：CrowdLens Edge

首页必须提供两个明确入口：

1. **Simulation Mode**：输入或选择 Simulator 地址、设备/摄像头 ID，从局域网获取对应视角的照片和 JSON，预览后自动或手动转发到配置的接收端。
2. **Camera Mode**：调用 CameraX 实现真实摄像头预览、拍照与上传；支持手动拍照，前台定时拍照作为计划功能。授予相机权限后才进行采集。

公共功能：接收端配置（至少支持基础地址与上传路径，或完整上传 URL）、协议模式、设备 ID、摄像头 ID 配置；统一按 CapturePacket V1 封装 `image` + `metadata`；发送状态、连接状态、响应信息及最近传输记录。前台运行即可，不承诺后台持续采集。

模拟模式与真实相机模式使用相同上传契约与 CapturePacket V1 元数据；模拟模式应保留 PC 下发的原始批次 ID、源帧编号和标定引用，而不是重建源采集时间，并补齐设备、采集等 Edge 侧字段。真实相机模式可由用户选择采集会话与批次；未完成标定的照片后续仅做单图检测。

### 3.4 通信契约（V1 草案）

正式图像传输统一采用 `HTTP multipart/form-data`，字段 `image` 为二进制 JPEG，`metadata` 为 JSON（CapturePacket V1，见 §4.2）。阶段 1 的测试接收端与阶段 2 的正式 Server 使用同一上传契约和元数据结构，区别仅在接收端行为：阶段 1 保存到本地测试目录并记录校验信息，阶段 2 写入 SQLite 与 MinIO。`packages/contracts/capture.schema.json` 及示例在阶段 1 即建立，由 Simulator、Edge 和后续 Server 共用；阶段 1 不得另定义一套测试专用 JSON 或字段名。

| 接口 / 主题 | 方向 | 用途 |
| --- | --- | --- |
| `GET /api/v1/devices/{device_id}/next-capture` | Edge → Simulator | 获取分配的当前帧、JSON、图片 URL |
| `GET /api/v1/images/{image_id}` | Edge → Simulator | 下载 JPEG |
| `POST /api/v1/test/uploads` | Edge → 测试接收端 | 测试回传图像与 CapturePacket V1 元数据；multipart 字段与阶段 2 `POST /api/v1/captures` 相同 |
| `crowdlens/v1/devices/{device_id}/commands` | PC → Edge | 批次通知、采集控制测试 |
| `crowdlens/v1/devices/{device_id}/status` | Edge → PC | 状态与确认消息 |

以上路径和主题是待冻结的 V1 建议，不是已有实现。手机端接收端配置必须支持切换完整上传 URL（或基础地址 + 上传路径）；阶段 1 默认指向 Simulator 测试接收端，阶段 2 仅将配置改为 Server 的 `POST /api/v1/captures`，不修改采集、元数据构造与上传代码。测试接收端响应至少包含与正式接口一致的公共字段（`capture_id`、是否接受的状态、接收时间），并可附加字节数、SHA-256 等测试字段；Edge 只依赖公共字段。模拟模式下 PC 下发的 JSON 至少提供 CapturePacket V1 中源侧字段（如 `session_id`、`scene_id`、`batch_id`、`sequence`、`source_frame_id`、`source_timestamp`、`calibration_id`），Edge 补齐 `device_id`、`camera_id`、`capture_id`、`captured_at`、`sent_at`、`image` 等字段。

阶段 1 与最终系统的数据流一致：PC Simulator 下发同步帧 → Android Edge（模拟或相机模式）封装 CapturePacket V1 并通过 HTTP multipart 上传 → PC 侧接收端（阶段 1 为 Simulator 测试接收端，阶段 2 起为正式 Server）→ 检测/融合与 CrowdLens Studio。Simulator 的下发接口不随上传接收端切换而改变，手机端不开放 HTTP 服务端口。

阶段 1 已取消 MQTT 小图传输实验：图像只通过 HTTP multipart 上传，MQTT 仅用于设备在线状态上报与批次命令通知（QoS 1 可作为默认测试值；QoS 1 可能重复，完整幂等逻辑延后至阶段 5）。

### 3.5 交付与验收

- 可运行的 PC 平台、Android 工程及可安装的 Debug APK；提供局域网 IP、端口与防火墙配置说明。
- 至少三个逻辑视角的同步样例；Simulator 支持任意数量的视角条目与模拟客户端，优先三部手机进行联调，如设备不足，可用单部手机切换 ID 验证并如实记录限制，最终完整演示仍以三个终端为目标。
- 手机能接收指定视角的照片并通过 HTTP 回传，真实拍照模式也能上传同结构的数据包。
- 阶段 1 样例来自 WILDTRACK c2、c5、c6 同步帧，至少包含三个视角的同步批次，并记录源帧编号、数据来源与使用声明。
- 阶段 1 回传的元数据必须通过 CapturePacket V1 JSON Schema 校验，测试接收端按公共响应字段返回结果；保留从阶段 1 切换接收端到阶段 2 正式 Server 的迁移验证依据。
- MQTT 设备 `status` 在线/离线与 `commands` 批次通知可验证；图像上传只走 HTTP，并记录校验值及传输耗时。
- PC 控制台能查看实际传输记录，证明数据没有串视角；记录 HTTP 与 MQTT 测试结果，不声称已经完成弱网可靠性验证。

**阶段门槛：** 本阶段交付物能够在理想局域网条件下独立运行，形成可复用的真实数据生产端。

## 4. Phase 2 — 数据持久化与单图检测（Storage & Detection）

> 2026-12-19 已确认细化为三个小阶段（详见 `apps/server/Prompt.md`）：**Phase 2.1 Database Design**（数据库设计、SQLite 迁移、标定导入、数据库学习 Demo）、**Phase 2.2 Detection Engine**（独立人员检测引擎）、**Phase 2.3 Storage & Integration**（正式 Server 上传、MinIO 持久化、检测接入与 Phase 1 联调）。每个小阶段结束后必须停止开发，等待项目负责人人工 Review Gate 批准，禁止一次性实施三个小阶段。2026-12-19 项目负责人同时确认跳过 Prompt.md 第 15 节的 MinIO/FastAPI/Redis 独立学习 Demo。

### 4.1 目标与范围

建立 CrowdLens Server 正式数据接入 API、SQLite 表结构、独立 Detection Engine、MinIO 对象存储及查询接口。使用阶段 1 的真实 Simulator 与 Android App 验证数据写入及读取。Server 只管理逻辑相机视角，不管理物理采集设备；取消 device 表与 scene_region 表，场景是最小空间统计及告警单位（一个场景一个 `alarm_threshold`）；本阶段不实现空间融合、跨视角去重、密度热力图、正式告警系统、Vue 管理界面及复杂故障恢复。

### 4.2 统一 CapturePacket V1

下列 JSON 为元数据示例；实际字段约束应写入 `packages/contracts/capture.schema.json`。该 Schema 与示例在阶段 1 即建立并由 Simulator、Edge 共用，阶段 2 Server 直接复用，不新增或重命名 Edge 字段。时间统一使用带时区的 ISO 8601/RFC 3339 UTC 字符串；服务器时间由服务器生成。

```json
{
  "schema_version": "1.0",
  "capture_id": "550e8400-e29b-41d4-a716-446655440000",
  "session_id": "SESSION_001",
  "scene_id": "SCENE_001",
  "device_id": "EDGE_001",
  "camera_id": "CAM_001",
  "batch_id": "BATCH_00125",
  "sequence": 125,
  "source": "simulation",
  "calibration_id": "CAL_CAM001_V1",
  "captured_at": "2026-12-14T08:00:00.125Z",
  "sent_at": "2026-12-14T08:00:00.380Z",
  "source_frame_id": "00000125",
  "source_timestamp": null,
  "image": {"width": 1920, "height": 1080, "format": "jpeg"}
}
```

| 字段 | 约束与用途 |
| --- | --- |
| `capture_id` | 每次实际采集的全局唯一 ID；阶段 5 补传沿用该 ID |
| `session_id` / `scene_id` | 区分实验会话与物理场景 |
| `device_id` / `camera_id` | 物理手机与逻辑视角分离 |
| `batch_id` / `sequence` | 同步批次及会话内顺序；跨会话不能仅凭 batch_id 关联 |
| `source` | `simulation` 或 `camera` |
| `calibration_id` | 对应有效标定版本；普通手持拍照可为空 |
| `captured_at` | 模拟事件时间（PC 统一提供）或真实相机采集时间 |
| `source_frame_id` / `source_timestamp` | 数据集原始帧与源时间，可空；不得伪造绝对拍摄时间 |
| `sent_at` / `received_at` | 发送、服务器接收时间；后者由 Server 记录，不信任客户端提供值 |
| `image` | 图像实际尺寸与格式；Server 解码校验 |

不要求阶段 1/2 实现复杂时钟校正；必须保留上述时序及身份字段，以便阶段 5 无须破坏接口。

### 4.3 数据库与对象存储

完整项目保留十张候选业务表，Phase 2.1 实际建立前七张：`scene`、`camera`、`camera_calibration`、`capture_session`、`capture_batch`、`photo`、`detection_result`；`fusion_result`、`density_grid`、`alarm` 留待后续阶段。DDL 与迁移脚本必须版本化（Alembic），字段字典与 CapturePacket V1 字段映射见 `docs/architecture/database-design.md`。

| 表 | 核心字段 / 用途 |
| --- | --- |
| `scene` | `scene_id`、名称、描述、世界坐标原点与单位、`width_m`/`height_m`、单一 `alarm_threshold`、时间戳 |
| `camera` | 逻辑相机 `camera_id`、`scene_id`、名称、`enabled`、时间戳；不得包含物理设备绑定或 `device_id` |
| `camera_calibration` | `calibration_id`、`camera_id`、版本、图像尺寸、内参/畸变/旋转/平移/单应矩阵 JSON、来源与坐标/预处理说明、`is_active`、创建时间；`(camera_id, version)` 唯一，同一相机最多一个有效版本，已被历史图片引用的版本不得覆盖 |
| `capture_session` | `session_id`、`scene_id`、名称、`source`、`expected_camera_ids`、`capture_interval_ms`、`status`、`started_at`/`ended_at`、`created_at` |
| `capture_batch` | 联合主键 `(session_id, batch_id)`、`sequence`、可选覆盖 `expected_camera_ids`、`scheduled_at`、`status`、`created_at`/`completed_at`；received/missing 等派生指标查询计算 |
| `photo` | `capture_id`、`session_id`、`batch_id`、`camera_id`、可空 `calibration_id`、三组时间、`source_frame_id`/`source_timestamp`、尺寸/格式、`object_key`、`size_bytes`、`sha256`、`schema_version`；同批次同视角唯一，不存 `device_id` 与图片 BLOB |
| `detection_result` | `detection_id`、`capture_id`、`model_version`、`config_hash`、`inference_config`、`boxes`（xyxy+置信度 JSON）、`person_count`、`inference_ms`、`created_at`；`(capture_id, model_version, config_hash)` 唯一，零人合法，失败不得冒充 0 人 |
| `fusion_result` | 后续阶段：会话、批次、结果版本、配置版本、融合人数、位置及质量摘要 |
| `density_grid` | 后续阶段按计算成本重新评估是否独立持久化 |
| `alarm` | 后续阶段：场景（最小告警单位）、批次、阈值、人数、级别、产生时间、确认状态 |

数据库使用 SQLite（SQLAlchemy ORM + Alembic 迁移）；连接统一开启外键约束，使用 WAL 与 busy_timeout 缓解写锁。时间统一 UTC，SQLite 使用 ISO-8601 毫秒级文本（如 `2026-12-16T09:00:00.125Z`）以保证协议精度与字典序。`capture_id` 全局唯一；`photo` 以 `(session_id, batch_id)` 联合外键引用批次，以 `(camera_id, calibration_id)` 约束标定与相机一致，并要求 photo 相机与 session 属于同一场景；同批次同逻辑相机仅允许一张有效图片。`scene_id`、`source`、`sequence` 从会话与批次派生，不在 photo 重复存储。阶段 5 再完善重传幂等、事务补偿与迟到版本更新。

原图存 MinIO，SQLite 只存对象 key、元数据及业务结果，不在业务表中保存大图 BLOB。对象 key 沿用 `raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg`。标定及结果必须能够追溯到实际采用的版本。WILDTRACK C2/C5/C6 对应逻辑相机 `CAM_002`/`CAM_005`/`CAM_006`，标定 ID 为 `CAL_CAM_002_V1`/`CAL_CAM_005_V1`/`CAL_CAM_006_V1`；WILDTRACK 原生世界坐标为厘米、地面 Z=0，与 CrowdLens 米制坐标间仅需除以 100，场景 `SCENE_ETH` 原点 (-3,-9) m、范围 12m×36m。

### 4.4 正式 API 草案

| 方法及路径 | 用途 |
| --- | --- |
| `POST /api/v1/captures` | 接收 image + metadata，返回 capture_id 与接收状态 |
| `GET /api/v1/captures/{capture_id}` | 查询图像元数据 |
| `GET /api/v1/captures` | 按场景、视角、会话、时间分页查询 |
| `GET /api/v1/captures/{capture_id}/image` | 获取原图或受控访问 URL |
| `GET /api/v1/sessions/{session_id}/batches` | 批次查询 |
| `GET /api/v1/scenes` | 场景配置查询 |
| `GET /api/v1/cameras` | 逻辑摄像头及标定引用查询 |

正式端点只在对象与元数据均成功写入后返回接收成功。由于 MinIO 和 SQLite 不共享事务，阶段 2 至少避免返回虚假成功并记录失败；崩溃恢复、孤儿对象清理、复杂一致性策略集中到阶段 5。上传、查询接口提供 OpenAPI 文档、错误码及调用示例。MQTT 正式状态/结果主题沿用统一命名空间，阶段 2 可先验证状态消息；检测结果通知在阶段 3 实现。

### 4.5 交付与验收

交付后端工程、数据库 DDL/迁移、独立 Detection Engine、接口文档及联调测试记录。

以阶段 1 的 Android App 仅切换配置中的接收地址与上传路径（改为 `POST /api/v1/captures`），验证两个入口均能写入 SQLite 与 MinIO，且无需修改采集、元数据构造与上传代码；发送三视角多批次样本（至少 10 组同步批次共 30 张），查询批次、摄像头和时间索引，核验元数据、对象数量及哈希一致性；检测结果可追溯且复用已有结果不重复推理。保存实际请求、响应、查询和耗时记录。真实手机未标定拍照图像可正常上传与检测且不得误赋 WILDTRACK 标定；没有真实设备时该验收项必须标记待验证。

**阶段门槛：** 形成可持续使用的正式数据通道，后续算法能够按照会话、批次、摄像头读取原图与配置。

## 5. Phase 3 — 视觉识别与多视角融合（Analytics，核心阶段）

### 5.1 目标与数据集

实现单图检测与人数计数、地面坐标映射、N 视角空间去重、热力图、区域统计及批量异步处理。最重要的交付物是独立的 `CrowdLens Fusion Engine`，而非仅能在某个数据集或三个固定摄像头上运行的脚本。

主数据集采用 WILDTRACK（<https://www.epfl.ch/labs/cvlab/data/data-wildtrack/>），三视角固定为 c2、c5、c6（Camera 2、Camera 5、Camera 6）。CityStreet（<https://visal.cs.cityu.edu.hk/research/citystreet/>）作为三视角密度估计参考。CrowdHuman、ShanghaiTech 可作为单图识别参考。数据集下载、许可、标定、图像及标注须在实际使用前核对并记录；不得将回放数据冒充真实自采数据。全部采用公开数据替代自采以及三个时段的验收口径应由指导教师确认。

参考研究项目：

- MVDet：<https://github.com/hou-yz/MVDet>，参考多视角地面投影与融合。
- Wide-Area-Crowd-Counting：<https://github.com/zqyq/Wide-Area-Crowd-Counting_CVPR2019>，参考地面密度图估计。
- OpenCV：<https://github.com/opencv/opencv>，参考标定与透视变换。

参考项目不等于已集成代码；复用前核对许可、依赖及输入输出约定。优先实现轻量几何基线，不强制训练完整多视角深度网络。

### 5.2 Detection Engine：已提前至 Phase 2.2 交付

输入图像，输出检测框、置信度、人数、图像尺寸及模型版本。首选 YOLOv8n COCO `person` 类；其输出是人体框而非人头框。Detection Engine 的接口、性能、精度实验与 Review Gate 按 `apps/server/Prompt.md` 的 Phase 2.2 执行；Phase 3 直接复用其持久化检测结果，不重复执行 YOLO。

```python
# 示意接口，具体类型定义在各自包内
class DetectionEngine:
    def detect(self, image: ImageInput) -> DetectionResult:
        ...
```

`DetectionResult` 至少包含 `capture_id`、`camera_id`、`image_size`、`boxes`（xyxy + confidence）、`person_count`、`model_version`。单视角检测可独立计算与展示，不依赖其他视角到齐。

### 5.3 Fusion Engine：配置驱动、视角数量无关

**必要输入不是只有摄像头 XY、扇形与人数。** XY、朝向、FOV 和有效距离可以描述名义覆盖区域，但无法唯一确定照片中某个人的地面位置。要生成物理空间热力图，必须提供像素到统一地面坐标的映射参数，或者直接提供已投影的世界坐标观测。

引擎只依赖明确的数值数据与配置，不依赖 SQLite、MinIO、MQTT、FastAPI、YOLO 权重、Android 或某一数据集目录。数据读取、检测和持久化由 Server/适配器承担。不得在核心算法中写死 `camera_1/2/3`、场景范围、摄像头数量、固定阈值或数据集专属坐标转换。

| 输入 | 必要数据 |
| --- | --- |
| `SceneConfig` | 统一地面坐标原点及轴方向、米制单位、边界/ROI、网格分辨率、可选区域多边形 |
| `CameraConfig[]` | 唯一 ID、安装位置 XYZ、姿态、视野扇形/有效观测多边形、标定引用与版本、图像尺寸 |
| 标定模型 | 图像到地面 H 矩阵，或 K/R/t 与畸变参数；也可用至少四组非退化平面对应点求 H |
| `CameraObservation[]` | 每视角检测框及置信度，或已转换的世界坐标；批次、采集时间、视角及标定版本 |
| `FusionOptions` | 匹配距离、最低置信度、高斯核尺度、网格参数及其他可配置阈值 |

建议统一坐标约定：右手世界坐标，地面 `Z=0`，单位米，X/Y 方向和原点由 SceneConfig 明确声明；图像像素坐标以左上角为原点，x 向右、y 向下。摄像头外参转换、图像旋转/缩放/裁剪、畸变处理必须保持标定坐标系一致。摄像头移动或变焦导致映射变化时必须使用新标定，普通手持照片不得套用旧 H。

如果输入为检测框，使用人体框底边中心点近似脚点。对于脚部不可见或严重截断情况记录风险；无法可靠投影的检测不得伪造位置。摄像头扇形可供前端布局编辑，但真实覆盖优先采用标定后有效地面 ROI；修改扇形并不自动产生新的正确 H 矩阵。

### 5.4 独立接口及输出

```python
def fuse(
    scene_config: SceneConfig,
    camera_configs: list[CameraConfig],
    observations: list[CameraObservation],
    options: FusionOptions,
) -> FusionResult:
    """Fuse an arbitrary number of calibrated views of one scene and batch."""
    ...
```

接口要求：以摄像头 ID 关联配置与观测，不依赖列表固定顺序；允许任意合法的 N（阶段 3 测试 N=1、2、3、4+ 的完整输入场景）；支持同一组输入与参数的可复现计算。阶段 3 的 N=1/2 测试指配置本来就只有一/两个视角，并非提前实现网络丢失后的降级状态机。

```text
Detection Result × N       Scene + Camera Config
         │                          │
         └──────────────┬───────────┘
                        ▼
                Coordinate Projection
                        ▼
                Valid ROI / Visibility
                        ▼
           Spatial Association & Deduplication
                        ▼
               Fused Ground Positions
                        ▼
              Grid Density / Gaussian KDE
                        ▼
         Heatmap Grid + Counts + Region Statistics
```

输出契约至少包括：

- `fused_positions`：去重后的人员世界坐标及来源摄像头集合。
- `person_count`：去重后有效人数；与单视角人数分离。
- `density_grid`：二维数值矩阵，包含原点、行列数、网格尺寸、轴方向与单位（人/m²）。
- `coverage_mask`：有效地面观测范围；场景之外或未覆盖区域不可默认为零密度。
- `region_stats`：各 ROI 的人数、面积及平均密度；明确区域重叠时的计数口径。
- `heatmap`：可选渲染结果（PNG 或 RGBA），默认输出数值网格供前端自主着色；不只返回一张 RGB 图片。
- `metadata`：算法版本、标定/场景版本、批次、耗时、有效视角数；阶段 5 扩展质量与修订字段。

### 5.5 算法基线

1. **投影**：经必要畸变校正后，使用 `H` 将脚点投影至地面，齐次归一化并过滤无效点及 ROI 外点。标定无效则显式报错，不采用随意矩阵。
2. **关联**：使用地面距离门限与跨摄像头匹配，可先采用最近邻/匈牙利匹配；DBSCAN 可作为对照，但必须避免同一摄像头的两个不同人员被合并，也须防止传递聚类误合并。
3. **融合**：按检测置信度或可验证的标定质量权重合并位置；保留来源视角。阈值可配置，通过标注数据验证。
4. **密度计算**：以人员坐标为中心构建高斯核，网格单位为人/m²。有限网格内需处理边界截断，使每个有效人员的离散密度积分约为 1；验证 `sum(grid_valid) × cell_area ≈ person_count`。
5. **区域统计**：人员点落入多边形获得区域人数，区域密度按有效面积及明确口径计算。网格色阶由显示端决定，不改变物理密度值。

### 5.6 Server 集成与批量处理

使用阶段 2 的数据与标定配置实现：上传后生成检测任务 → 保存单图结果 → 理想批次按预期视角组装 → 调用 Fusion Engine → 持久化结果 → 通过 MQTT 发布轻量结果通知。批量异步处理使用 Redis 队列与 Python Worker（具体任务库待定），提供任务状态与批量处理接口。

此阶段假定预期视角完整且同步；实际缺失时可以返回明确的“批次未齐”状态，不实现超时降级、迟到重算和预测补全。基础人数阈值告警、趋势聚合及查询接口应在阶段 3–4 联调完成，阶段 4 不必重写算法。

### 5.7 独立算法包目录

```text
packages/fusion-engine/
├── pyproject.toml
├── README.md
├── src/crowdlens_fusion/
│   ├── models.py
│   ├── engine.py
│   ├── calibration/
│   ├── geometry/
│   ├── association/
│   ├── density/
│   └── visualization/
├── examples/
│   ├── synthetic_scene/
│   └── dataset_adapter/
└── tests/
```

公开数据集适配器负责将原生标定和坐标转换为统一契约，核心引擎不得导入数据集适配器。算法包应可在没有 Server、数据库、Broker 的环境下单独安装、运行测试和生成示例热力图。

### 5.8 交付与验收

- 独立 Detection Engine 与 Fusion Engine、接口文档、可运行示例、配置样例、单元及集成测试。
- 合成标定点验证投影、跨视角重复检测去重、同摄像头相邻人员不被错误合并、输入顺序变化、不同场景与不同 N、区域统计、密度积分。
- 使用真实公开数据集同步图像及标注验证单图计数和地面定位；记录单视角、简单叠加、融合后的人数误差与定位误差，按同一有效 ROI 对比真实位置标注。
- 保存可视化样例：三路原图、人体框、融合地面点、俯视热力图；记录 CPU/硬件、模型版本、网格分辨率与真实运行时间。
- 使用阶段 1/2 的真实链路触发自动推理及融合，验证结果可查询、可回放，不仅依赖离线脚本。

**阶段门槛：** 核心算法已脱离特定数据集和视角数量，真实三视角样本能够产生有空间坐标意义的统一热力图，具有可量化的测试记录。

## 6. Phase 4 — Vue 应用层（Application）

### 6.1 目标与设计方向

在已有数据通道和算法结果之上构建 CrowdLens Studio，交付现代、统一、清晰的 Web 管理系统。前端以 API 返回结果为准，不重复实现投影、去重或密度算法，不用静态图表代替真实业务数据。

采用 Vue 3 + Vite + TypeScript + ECharts。推荐桌面优先的侧栏导航、顶部场景/会话选择、统一卡片与栅格布局，兼容手机浏览器基本操作。设计统一色板、间距、字体、状态语义，支持空数据及加载状态。热力图使用固定或明确标注的密度色阶，支持坐标轴与单位，避免不同帧自动缩放造成误读。

### 6.2 页面与业务模块

| 页面 | 功能 |
| --- | --- |
| Overview | 最新批次融合人数、区域密度、设备/视角信息、告警摘要 |
| Camera Monitoring | 多视角原图及检测框、单视角人数、采集时间、同步批次 |
| Scene & Calibration | 场景尺寸、摄像头 XY/姿态/FOV、标定导入或四点对应标定、ROI 编辑与保存 |
| BEV Heatmap | 俯视网格密度、人员点、摄像头与视野、区域边界、覆盖掩码、时间选择 |
| Historical Analytics | 人数曲线、区域趋势、批次回放、按场景/时段过滤 |
| Alarm Management | 超员阈值配置、告警展示、记录查询及确认 |
| Device Management | 逻辑摄像头与标定配置展示（不管理物理设备） |

场景编辑器的扇形是布局规划/视野展示元素，不可替代标定映射。保存配置时需检查合法性并区分标定有效状态。场景或摄像头配置版本变更不得悄悄改变历史结果的解释。

实时展示可通过 Server 转发 MQTT 为 WebSocket/SSE（或 MQTT over WebSocket，具体方案待定），历史数据通过 REST 查询。前端不直接连接 SQLite/MinIO 管理端口，也不内置服务凭据。

### 6.3 交付与验收

交付 Vue 工程、构建产物、页面说明、启动文档与真实链路演示。使用三部手机/三个逻辑视角发送同步数据，网页实时展示原图、检测框、独立计数、融合热力图、区域及人数趋势；调整区域阈值验证告警与记录查询；通过历史批次回放检查数据来源和时间正确性。前端截图及演示录屏应与实际系统一致。

**阶段门槛：** 完成理想条件下的全部基本及计划进阶功能，包括原开题报告中的批量异步处理；可端到端演示，不依赖手工插入数据库或假数据。

## 7. Phase 5 — 鲁棒性、故障处理与性能优化（Resilience）

### 7.1 目标

在阶段 4 已稳定跑通的基础上，系统性修复遗留缺陷并增加弱网容错。优先处理物联网数据质量与三视角同步，不引入重型流处理系统或未经验证的复杂预测网络。

### 7.2 必做机制

| 问题 | 实施方案 |
| --- | --- |
| 网络断开/上传失败 | Android 本地文件与持久化队列、指数退避重试、恢复后补传 |
| 重复上传 | capture_id 幂等、唯一约束、相同 ID 不同内容显式冲突、任务去重 |
| 乱序到达 | 按事件时间和会话批次归档，不用到达顺序覆盖较新结果 |
| 采集时间偏差 | 区分采集、接收、处理时间；校时及误差记录，按最大视角间采集时间差判断 |
| 部分视角缺失 | 超时触发 2/1 视角降级融合，计算有效覆盖，标注未知区域 |
| 全部视角缺失 | 输出无数据状态，不将人数记为零 |
| 迟到图像 | 有限修订窗口内重新融合原批次，增加 revision；超窗按归档策略处理 |
| 设备离线 | MQTT 心跳、最后活动时间、离线状态及视野覆盖变化 |
| 跨存储失败 | 失败任务恢复、孤儿对象清理、重试与一致性核验 |
| 结果质量变化 | 数据完整率、有效覆盖率、采集时间差、结果年龄与质量标记 |

关键规则：以采集时间匹配，以服务器接收/调度时间管理等待；即使 batch_id 相同，实际拍摄时间偏差过大也不可强行融合。模拟数据的源时间与回放事件时间保持区分。真实手机时钟需同步或记录误差，无法可靠对齐时标记不确定。

批次同步由 Server 的 Batch Synchronizer 负责；Fusion Engine 只消费经过筛选的观测和配置，保持纯算法边界。批次生命周期（等待/修订开放/已结束）与数据质量（完整/部分/空/时间不匹配）分别记录。

### 7.3 初始可调策略（待实测）

| 参数 | 建议初值 |
| --- | --- |
| 演示回放周期 | 5 s |
| 业务采集周期 | 15 min（原报告口径） |
| 最大视角间采集时间差 | 500 ms |
| 批次首次等待 | 3 s（按明确的服务器批次截止时刻） |
| 允许迟到修订窗口 | 30 s |
| 心跳周期 / 离线判定 | 5 s / 15 s |
| 重试间隔 | 1、2、4、8 s，之后按配置上限处理 |

完整率 = 有效视角数 / 预期视角数；覆盖率 = 有效视角覆盖的目标 ROI 面积 / 目标 ROI 面积。覆盖率不是检测精度；不得直接按覆盖率比例外推全场人数。未覆盖网格标记 unknown/null，前端以独立掩码显示，不能渲染成零密度。缺失观测不能导致已有告警被无依据解除。若显示历史估计，必须明确标记数据年龄，并与当前观测分离。

### 7.4 故障注入与验收

在 Simulator 增加逐视角延迟、丢帧、乱序、重复、采集时钟偏移等可控注入，在 Studio 增加诊断页面与降级状态。至少执行以下测试并保留证据：

| 用例 | 预期结果 |
| --- | --- |
| 3 视角正常 | 完整融合，正常入库 |
| 1 视角晚到 | 首次降级，修订窗口内补算同一批次 |
| 1 或 2 视角永久缺失 | 双/单视角降级，未知区域明确显示 |
| 3 视角均缺失 | 无数据，不输出虚假零人数 |
| 重复上传 | 不重复存储业务记录或计数 |
| 批次逆序到达 | 历史正确，最新看板不被旧批次回滚 |
| 采集时间差超阈值 | 不融合不匹配视角，记录原因 |
| 手机断网后恢复 | 队列补传，原 capture_id 与事件时间不变 |
| 标定版本更新 | 使用对应版本，不跨版本误投影 |
| 存储/Worker 故障 | 不返回虚假成功，可恢复或明确失败 |

对真实标注数据比较不同视角组合的计数/定位误差、覆盖率、首次结果延迟和修订延迟。报告实际吞吐量、成功率与已知局限。单图结果不等待其他视角，完整融合时延单独测量。性能优化与 INT8 量化、短信通知按时间决定，不作为前四阶段阻塞项。

**阶段门槛：** 理想链路不退化，常见异常可重复触发、被正确识别并得到明确处理；任何无法保证的情况以真实质量状态体现，不伪造完整结果。

## 8. Phase 6 — 最终报告与交付（Documentation）

输出符合课程要求的项目报告、部署与使用手册、接口协议说明、数据库设计、算法说明与测试记录、答辩演示材料。报告以原开题报告和本项目实际实现为依据，区分预期、实现与验证，不捏造实验数据。

建议报告结构：项目背景与工程需求；五层总体架构与技术选型；PC/Android 双模式感知；通信协议与数据库；YOLO 检测、空间标定与 N 视角融合；Vue 系统展示；鲁棒同步与故障实验；性能和精度评估；局限及未来扩展；参考文献与开源许可。

最终交付：完整源代码、APK、配置模板、数据库迁移、部署脚本、数据集获取与预处理说明、独立算法包、测试结果、使用手册、报告及演示录屏。提供从干净环境启动项目、导入样例、完成全链路演示的步骤；记录实际使用的系统、硬件及依赖版本。

### 8.1 原开题报告验收目标（保留，尚未验证）

| 指标 | 原目标及后续验证口径 |
| --- | --- |
| 人数精度 | 0–20 人单图绝对误差 ≤2 人；20 人以上场景平均相对误差 ≤15% |
| 单图时延 | 1920×1080 上传至看板 ≤3 s（CPU 环境）；记录端到端计时边界 |
| 热力图 | 渲染 ≤200 ms；区分算法生成耗时与前端渲染耗时 |
| 告警 | 超员判定至看板弹出 ≤5 s；说明完整/降级观测条件 |
| 落库 | 记录落库成功率 ≥99%；说明测试数量和失败定义 |
| 数据规模 | ≥200 张，原要求覆盖 3 个时段、2 种拍摄角度；公开数据替代自采的口径待确认 |
| 趋势 | 连续 10 张序列照片与人工计数趋势同向率 ≥90%；明确相等变化及相邻差分的计算方式 |
| 热力图积分 | 原报告要求与人数偏差 ≤10%；本方案用归一化网格积分验证 |
| 批量处理 | 原报告建议 20 张端到端 ≤30 s；记录硬件与并发设置 |

多视角融合精度、定位误差、降级质量指标属于本方案新增验证项，不应直接用原单图验收指标替代；其阈值在阶段 3 获取真实实验基线后确定。

## 9. Agent 执行规则与当前状态

- 当前任务以用户指定的阶段为准；若未指定具体开发任务，默认从阶段 1 开始，不自动启动后续阶段。
- 每次开始先检查仓库、运行环境、已有配置与阶段记录；只创建当前需要的文件夹和依赖。
- 编写、修改或重构代码前阅读并执行 §2.1 与根目录 `代码风格约束.md`，交付前按该规范第 10 节检查实际代码或 Diff。
- 协议优先于组件内部实现；任何字段变更同时更新 JSON Schema、示例、消费者与兼容说明。
- 每个阶段使用最小可复现实例、自动测试及至少一次真实组件联调作为交付依据。禁止宣称未经实际执行的测试已通过。
- 不自行把单体后端拆成微服务；不提前实现复杂认证系统、分布式事务、Kafka/Flink、轨迹预测或商业化功能。局域网实验使用受限端口与调试配置，不暴露到公网；真实部署另行评估安全措施。
- 遇到未确认的业务决策，优先列出可逆的最小实现、依据及限制；涉及契约破坏或核心算法方向改变时再请求项目负责人确认。

### 9.1 当前决策与待验证事项

已确定方向：六阶段顺序；PC 管理平台与 Android 双模式采集；五层架构；SQLite 替代 MySQL（SQLAlchemy + Alembic）；HTTP 与 MQTT 通信实验；独立 N 视角融合模块；Vue 最终展示；鲁棒性集中在阶段 5；主数据集为 WILDTRACK，三视角固定为 c2、c5、c6；阶段 1 与阶段 2 共用 CapturePacket V1 与上传契约，仅切换接收端配置。Phase 2 细分为 2.1/2.2/2.3 三个小阶段并逐段人工 Review Gate；Server 只管理逻辑相机，无 device/scene_region 表，场景为最小告警单位；Prompt.md 第 15 节独立学习 Demo 已确认跳过。

建议但尚未冻结：各依赖版本、API 路径及 MQTT 主题、关联算法参数、UI 细节、任务队列实现、阶段 5 时间阈值。这些是设计初值，不是已验证结果。

外部待确认：数据集下载与许可、公开回放替代自采的课程验收口径、三部 Android 设备及局域网配置、CPU 实测性能与融合精度。

**当前里程碑：Phase 2.1 Database Design 与 Phase 2.2 Detection Engine 已通过项目负责人 Review（2026-12-21）；Phase 2.3 Storage & Integration 已交付并等待 Review Gate 3 审核。** Phase 2.3 交付 FastAPI 正式 Server、MinIO 原图存储、上传/查询/管理 CRUD API、服务层固定配置的单图检测接入、Vue Studio Demo 与业务接口文档（见根目录 `REVIEW.md`、`docs/stages/phase-02-3.md`、`docs/api/server-api.md`）；真实手机拍照上传项按要求仅提供测试环境，待项目负责人验证；未获 Gate 3 明确批准不得启动 Phase 3。

---

依据：课程《课题开题报告——需求分析与方案规划（视觉题3 视觉人数统计与人流密度分析）》（2026-12-01）及项目负责人后续讨论。本文中的扩展架构、接口、算法与测试方案均为设计建议，实际实施以版本化代码、契约及实测记录为准。
