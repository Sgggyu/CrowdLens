# CrowdLens 数据库设计（Phase 2.1）

记录日期：2026-12-19

## 1. 设计范围与已确认决策

Phase 2.1 建立七张核心业务表：`scene`、`camera`、`camera_calibration`、`capture_session`、`capture_batch`、`photo`、`detection_result`。Phase 3 通过迁移 `0002_phase3_fusion` 为 `scene`、`camera` 增加融合配置字段，并新增 `fusion_result`、`alarm` 两张表；`density_grid` 不单独持久化，密度网格随 `fusion_result.density_grid` JSON 保存，详见 §9。

2026-12-19 项目负责人确认以下业务与数据库决策：

- 正式数据库由 MySQL 8.4 LTS 调整为 **SQLite 3**（SQLAlchemy ORM + Alembic 迁移）；原 MySQL/InnoDB、PyMySQL、MySQL Docker Compose 要求作废。SQLite 连接统一由 `create_database_engine` 开启 `PRAGMA foreign_keys = ON`、`journal_mode = WAL`、`busy_timeout = 5000`。
- Server 只管理逻辑相机视角，不管理物理采集设备：取消 `device` 表与设备绑定字段；CapturePacket 中的 `device_id` 只做协议校验后忽略。
- 取消 `scene_region` 表：场景是最小空间统计及告警单位，一个场景配置一个 `alarm_threshold`。
- 保留独立采集会话与同步批次；保存原始图片元数据与单图检测结果，供 Phase 3 直接复用检测结果。
- 当前阶段不实现空间融合、跨视角去重、密度热力图、正式告警、Vue 界面及复杂故障恢复。
- Prompt.md 第 15 节的 MinIO/FastAPI/Redis 独立学习 Demo 已确认跳过。

### 工程产物位置

| 产物 | 位置 |
| --- | --- |
| SQLAlchemy ORM 模型 | `apps/server/database/models/` |
| Alembic 迁移环境与初始迁移 | `apps/server/database/migrations/`、`migrations/versions/0001_initial_schema.py` |
| SQLite DDL 快照 | `apps/server/database/sql/schema.sql` |
| 测试数据初始化脚本 | `apps/server/database/scripts/init_test_data.py` |
| WILDTRACK 标定导入脚本 | `apps/server/database/scripts/import_wildtrack_calibrations.py` |
| 独立数据库学习 Demo | `labs/database/` |

## 2. 通用约定

### 2.1 标识符与约束

- 主键使用业务可读字符串（`scene_id`、`camera_id`、`calibration_id`、`session_id`、`batch_id`、`capture_id`、`detection_id`），其中 `capture_id`、`detection_id` 使用 UUID 字符串。
- 外键统一 `ON DELETE RESTRICT`，默认保护历史图片、标定和算法结果；应用不得通过级联删除清理历史业务数据。
- 布尔字段以 SQLite `INTEGER` 0/1 存储，并加 `CHECK (字段 IN (0, 1))`。
- 矩阵、向量、列表和检测框使用 SQLite `JSON` 文本列保存；时间列见下。

### 2.2 时间约定

CapturePacket V1 要求毫秒级 UTC 时间。SQLite 无原生 `DATETIME(3)`，本项目统一将时间保存为 **毫秒精度 ISO-8601 UTC 文本**，例如 `2026-12-16T09:00:00.125Z`，列类型为 `VARCHAR(24)`。

- 通过 `database.types.UTCDateTime` 在写入前把带时区时间转换为 UTC 字符串，读取后还原带 UTC 时区对象。
- 微秒部分截断到毫秒；不带时区的时间或非法格式会抛出 `ValueError`，不会静默写入。
- 固定格式字符串的字典序等价于时间顺序，可直接用于排序与范围查询。
- 服务器生成时间（`created_at`、`updated_at`、`received_at`）使用服务器 UTC 当前时间，不信任客户端提供值。

### 2.3 世界坐标约定

- CrowdLens 世界坐标：右手坐标系，地面 `Z = 0`，单位 **米**；`scene.coordinate_unit` 目前固定为 `'m'`。
- `scene.world_origin_x_m` / `world_origin_y_m` 声明场景坐标原点；有效场景范围为 `[origin_x, origin_x + width_m] × [origin_y, origin_y + height_m]`，`width_m` 沿 X 轴、`height_m` 沿 Y 轴。
- `SCENE_ETH` 对应 WILDTRACK：原点 `(-3, -9)` m，范围 `12m × 36m`（与 WILDTRACK 标注 positionID 网格换算公式一致：`X = -3 + 0.025*(ID % 480)`，`Y = -9 + 0.025*(ID // 480)`）。
- `camera_calibration.coordinate_unit` 记录该标定外参所属的原生坐标单位；WILDTRACK 导入记录的 `translation_vector` 保持原生 **cm**，与 CrowdLens 米制坐标的转换关系见 §6。

### 2.4 删除与历史保护策略

| 关系 | 删除父记录时行为 |
| --- | --- |
| `scene → camera`、`scene → capture_session` | `RESTRICT`，场景被相机或会话引用时不可删除 |
| `camera → camera_calibration`、`camera → photo` | `RESTRICT`，相机被标定或图片引用时不可删除 |
| `capture_session → capture_batch` | `RESTRICT` |
| `capture_batch → photo` | `RESTRICT` |
| `camera_calibration → photo` | `RESTRICT` |
| `photo → detection_result` | `RESTRICT` |

另外通过 SQLite 触发器保护历史标定参数：一旦 `camera_calibration` 已被 `photo` 引用，禁止通过 `UPDATE` 修改其标定参数、版本、相机或图像尺寸（允许切换 `is_active` 等非参数状态），防止历史图片解释漂移。

## 3. ER 图

```mermaid
erDiagram
    SCENE ||--o{ CAMERA : "1 对多"
    SCENE ||--o{ CAPTURE_SESSION : "1 对多"
    CAMERA ||--o{ CAMERA_CALIBRATION : "版本化标定"
    CAMERA ||--o{ PHOTO : "逻辑视角"
    CAMERA_CALIBRATION |o--o{ PHOTO : "可选标定引用"
    CAPTURE_SESSION ||--o{ CAPTURE_BATCH : "包含批次"
    CAPTURE_BATCH ||--o{ PHOTO : "同步批次图片"
    PHOTO ||--o{ DETECTION_RESULT : "多模型/配置结果"

    SCENE {
        string scene_id PK
        string name
        float world_origin_x_m
        float world_origin_y_m
        string coordinate_unit
        float width_m
        float height_m
        int alarm_threshold
    }
    CAMERA {
        string camera_id PK
        string scene_id FK
        string name
        boolean enabled
    }
    CAMERA_CALIBRATION {
        string calibration_id PK
        string camera_id FK
        int version
        int image_width
        int image_height
        json intrinsic_matrix
        json distortion_coeffs
        json rotation_matrix
        json translation_vector
        json homography_matrix
        string source
        string source_file
        string coordinate_unit
        boolean is_active
    }
    CAPTURE_SESSION {
        string session_id PK
        string scene_id FK
        string name
        string source
        json expected_camera_ids
        int capture_interval_ms
        string status
    }
    CAPTURE_BATCH {
        string session_id PK,FK
        string batch_id PK
        int sequence
        json expected_camera_ids
        string status
    }
    PHOTO {
        string capture_id PK
        string session_id FK
        string batch_id FK
        string camera_id FK
        string calibration_id FK
        string captured_at
        string sent_at
        string received_at
        string object_key
        string sha256
    }
    DETECTION_RESULT {
        string detection_id PK
        string capture_id FK
        string model_version
        string config_hash
        json inference_config
        json boxes
        int person_count
        float inference_ms
    }
```

## 4. 字段字典

### 4.1 scene

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `scene_id` | `VARCHAR(64)` PK，非空 | 场景业务 ID，如 `SCENE_ETH` |
| `name` | `VARCHAR(128)` NOT NULL | 场景名称 |
| `description` | `TEXT` NULL | 场景描述 |
| `world_origin_x_m` | `FLOAT` NOT NULL，默认 0 | 场景世界坐标原点 X（米） |
| `world_origin_y_m` | `FLOAT` NOT NULL，默认 0 | 场景世界坐标原点 Y（米） |
| `coordinate_unit` | `VARCHAR(16)` NOT NULL，默认 `'m'`，CHECK `='m'` | 世界坐标单位 |
| `width_m` | `FLOAT` NOT NULL，CHECK `> 0` | 场景 X 方向范围（米） |
| `height_m` | `FLOAT` NOT NULL，CHECK `> 0` | 场景 Y 方向范围（米） |
| `alarm_threshold` | `INTEGER` NULL，CHECK `>= 0` | 场景唯一人数告警阈值；NULL 表示尚未配置，Phase 3 告警启用前应设置 |
| `created_at` | UTC 文本 NOT NULL | 创建时间 |
| `updated_at` | UTC 文本 NOT NULL | 更新时间 |

不建立 `scene_region` 表；场景不再拆分多个业务区域。

### 4.2 camera

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `camera_id` | `VARCHAR(64)` PK，非空 | 逻辑相机视角 ID，如 `CAM_002` |
| `scene_id` | `VARCHAR(64)` NOT NULL，FK → `scene.scene_id` | 所属场景，`scene` 与 `camera` 一对多 |
| `name` | `VARCHAR(128)` NOT NULL | 逻辑视角名称 |
| `enabled` | `BOOLEAN` NOT NULL，默认 1，CHECK `0/1` | 是否启用 |
| `created_at` | UTC 文本 NOT NULL | 创建时间 |
| `updated_at` | UTC 文本 NOT NULL | 更新时间 |

索引：`ix_camera_scene_id (scene_id)`。

不做物理设备绑定，不保存 `device_id`。

### 4.3 camera_calibration

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `calibration_id` | `VARCHAR(64)` PK，非空 | 标定版本 ID，与 Phase 1 `CAL_{camera_id}_V1` 对齐，如 `CAL_CAM_002_V1` |
| `camera_id` | `VARCHAR(64)` NOT NULL，FK → `camera.camera_id` | 所属逻辑相机，`camera` 与标定一对多 |
| `version` | `INTEGER` NOT NULL，CHECK `>= 1` | 同一相机内递增版本号；`(camera_id, version)` 唯一 |
| `image_width` | `INTEGER` NOT NULL，CHECK `> 0` | 标定对应图像宽度（像素） |
| `image_height` | `INTEGER` NOT NULL，CHECK `> 0` | 标定对应图像高度（像素） |
| `intrinsic_matrix` | `JSON` NOT NULL | 3×3 相机内参矩阵 K（像素） |
| `distortion_coeffs` | `JSON` NOT NULL | 畸变系数数组（WILDTRACK intrinsic_zero 为 5 个 0） |
| `rotation_matrix` | `JSON` NOT NULL | 3×3 旋转矩阵 R（由 rvec 通过 Rodrigues 转换） |
| `translation_vector` | `JSON` NOT NULL | 3 元素平移向量 t（单位见 `coordinate_unit`） |
| `homography_matrix` | `JSON` NULL | 像素到地面单应矩阵；WILDTRACK 原生只提供 K/R/t，导入时为 NULL，Phase 3 可由标定参数计算 |
| `source` | `VARCHAR(64)` NOT NULL | 标定来源，如 `WILDTRACK` |
| `source_file` | `VARCHAR(255)` NOT NULL | 源标定文件相对路径，如 `calibrations/intrinsic_zero/intr_CVLab2.xml; calibrations/extrinsic/extr_CVLab2.xml` |
| `coordinate_unit` | `VARCHAR(16)` NOT NULL | 外参世界坐标单位，WILDTRACK 为 `cm` |
| `world_coordinate_note` | `TEXT` NOT NULL | 世界坐标系定义及与 CrowdLens 米制坐标转换说明 |
| `distortion_note` | `TEXT` NOT NULL | 畸变处理约定（WILDTRACK 使用 intrinsic_zero，图像已去畸变） |
| `preprocessing_note` | `TEXT` NOT NULL | 数据集图像预处理说明（PNG→JPEG 无旋转/裁剪/缩放） |
| `is_active` | `BOOLEAN` NOT NULL，默认 0，CHECK `0/1` | 当前有效标定标记；同一相机最多一个有效版本 |
| `created_at` | UTC 文本 NOT NULL | 创建时间 |

约束实现方式：

- `UNIQUE (camera_id, version)`（`uq_camera_calibration_camera_version`）保证同一相机版本号唯一。
- `UNIQUE (camera_id, calibration_id)`（`uq_camera_calibration_camera_id`）作为 `photo(camera_id, calibration_id)` 联合外键的目标唯一键。
- **同一相机最多一个有效标定**：部分唯一索引 `uq_camera_calibration_active_camera ON camera_calibration(camera_id) WHERE is_active = 1`。
- 新增来源、单位、坐标系与预处理说明字段的原因是标定必须可追溯来源、单位和预处理条件；这些字段为最小必要说明，不引入额外配置表。
- 已被引用标定禁止覆盖由触发器 `trg_camera_calibration_guard_referenced_update` 与导入脚本冲突检查共同保证。

### 4.4 capture_session

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `session_id` | `VARCHAR(64)` PK，非空 | 采集会话 ID |
| `scene_id` | `VARCHAR(64)` NOT NULL，FK → `scene.scene_id` | 所属场景 |
| `name` | `VARCHAR(128)` NOT NULL | 会话名称 |
| `source` | `VARCHAR(16)` NOT NULL，CHECK `IN ('simulation','camera')` | 数据来源；与 CapturePacket V1 `source` 一致 |
| `expected_camera_ids` | `JSON` NOT NULL，CHECK 非空 JSON 数组 | 本次任务预期逻辑视角集合，如 `["CAM_002","CAM_005","CAM_006"]` |
| `capture_interval_ms` | `INTEGER` NULL，CHECK `> 0` | 采集/发布间隔（毫秒）；协议未提供时为 NULL |
| `status` | `VARCHAR(16)` NOT NULL，默认 `'active'`，CHECK `IN ('active','ended')` | 会话状态 |
| `started_at` | UTC 文本 NULL | 会话开始时间；仅在服务端初始化配置明确提供时填写 |
| `ended_at` | UTC 文本 NULL | 会话结束时间；无结束事件时必须为 NULL |
| `created_at` | UTC 文本 NOT NULL | 记录创建时间 |

索引：`ix_capture_session_scene_id (scene_id)`。

### 4.5 capture_batch

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `session_id` | `VARCHAR(64)` PK 之一，NOT NULL，FK → `capture_session.session_id` | 所属会话 |
| `batch_id` | `VARCHAR(64)` PK 之一，NOT NULL | 批次 ID；联合主键为 `(session_id, batch_id)`，不同 Session 可使用相同 `batch_id` |
| `sequence` | `INTEGER` NOT NULL，CHECK `>= 0` | 会话内批次顺序，来自 CapturePacket `sequence` |
| `expected_camera_ids` | `JSON` NULL，CHECK 为 NULL 或 JSON 数组 | 批次预期视角覆盖值；NULL 表示继承所在 Session 的 `expected_camera_ids` |
| `scheduled_at` | UTC 文本 NULL | 目标采集时间；协议未提供调度信息时为 NULL |
| `status` | `VARCHAR(16)` NOT NULL，默认 `'pending'`，CHECK `IN ('pending','complete')` | 批次状态；Phase 2.1 不实现超时/修订状态机 |
| `created_at` | UTC 文本 NOT NULL | 记录创建时间 |
| `completed_at` | UTC 文本 NULL | 批次完成时间 |

索引：`ix_capture_batch_session_sequence (session_id, sequence)`；主键 `(session_id, batch_id)` 已覆盖按会话查询批次。`received_count`、`missing_count`、同步时间偏差等派生指标通过查询计算，不重复持久化。

### 4.6 photo

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `capture_id` | `VARCHAR(36)` PK，非空 | 采集全局唯一 UUID；阶段 5 补传沿用 |
| `session_id` | `VARCHAR(64)` NOT NULL | 会话 ID，参与联合外键 `(session_id,batch_id)` |
| `batch_id` | `VARCHAR(64)` NOT NULL | 批次 ID，参与联合外键 `(session_id,batch_id)` |
| `camera_id` | `VARCHAR(64)` NOT NULL，FK → `camera.camera_id` | 逻辑视角 ID |
| `calibration_id` | `VARCHAR(64)` NULL | 标定版本引用；非空时必须与 `camera_id` 匹配（联合外键→`camera_calibration(camera_id,calibration_id)`，NULL 时跳过该约束） |
| `captured_at` | UTC 文本 NOT NULL | 模拟事件时间或真实相机采集时间 |
| `sent_at` | UTC 文本 NOT NULL | Edge 发送时间 |
| `received_at` | UTC 文本 NOT NULL | 服务器接收时间（服务器生成） |
| `source_frame_id` | `VARCHAR(64)` NULL | 数据集源帧编号，如 `00000000` |
| `source_timestamp` | UTC 文本 NULL | 数据集源时间；WILDTRACK 无绝对时间，必须为 NULL |
| `width` | `INTEGER` NOT NULL，CHECK `> 0` | 实际 JPEG 宽度 |
| `height` | `INTEGER` NOT NULL，CHECK `> 0` | 实际 JPEG 高度 |
| `format` | `VARCHAR(16)` NOT NULL，CHECK `='jpeg'` | 图像格式 |
| `object_key` | `VARCHAR(255)` NOT NULL，UNIQUE | MinIO 对象 key：`raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg` |
| `size_bytes` | `BIGINT` NOT NULL，CHECK `> 0` | 原始 JPEG 字节数 |
| `sha256` | `VARCHAR(64)` NOT NULL，CHECK 长度 64 且小写 | 原始 JPEG SHA-256 十六进制摘要 |
| `schema_version` | `VARCHAR(16)` NOT NULL | CapturePacket schema 版本，当前 `1.0` |

约束与索引：

- 联合外键 `fk_photo_batch (session_id, batch_id) → capture_batch(session_id, batch_id)`。
- 外键 `fk_photo_camera camera_id → camera.camera_id`。
- 联合外键 `fk_photo_calibration (camera_id, calibration_id) → camera_calibration(camera_id, calibration_id)`，保证非空 `calibration_id` 属于同一 `camera_id`。
- 触发器 `trg_photo_check_scene_insert`、`trg_photo_check_scene_update` 检查 `photo` 的相机 `camera.scene_id` 与会话 `capture_session.scene_id` 相同。
- 唯一约束 `uq_photo_batch_camera (session_id, batch_id, camera_id)`：同一批次每个逻辑视角只允许一张有效原始图片。
- 唯一约束 `uq_photo_object_key (object_key)`。
- 索引：`ix_photo_camera_captured_at (camera_id, captured_at)`、`ix_photo_captured_at (captured_at)`；按会话查询可复用 `uq_photo_batch_camera` 的最左前缀 `session_id`。
- 不保存 `device_id`、`scene_id`、`source`、`sequence`，不保存图片 BLOB/Base64/预签名 URL；`scene_id` 由会话联表得到，`source` 由会话得到，`sequence` 由批次得到。

### 4.7 detection_result

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `detection_id` | `VARCHAR(36)` PK，非空 | 检测结果 UUID |
| `capture_id` | `VARCHAR(36)` NOT NULL，FK → `photo.capture_id` | 被检测图片，`photo` 与检测结果一对多 |
| `model_version` | `VARCHAR(128)` NOT NULL | 模型与权重可追溯版本（如模型名+权重文件名/权重 SHA-256） |
| `config_hash` | `VARCHAR(64)` NOT NULL，CHECK 长度 64 | 推理配置确定性序列化（UTF-8 JSON `sort_keys=True, separators=(',',':')`）后的 SHA-256 |
| `inference_config` | `JSON` NOT NULL，CHECK JSON 对象 | 实际推理参数，如 `confidence`、`iou`、`imgsz`、`max_det`、`device` |
| `boxes` | `JSON` NOT NULL，CHECK JSON 数组 | 原图像素坐标 xyxy 人体框数组，元素示例：`{"x1":..,"y1":..,"x2":..,"y2":..,"confidence":..}` |
| `person_count` | `INTEGER` NOT NULL，CHECK `>=0` 且等于 `json_array_length(boxes)` | 有效人体检测框数量；零人检测为 `boxes=[]`、`person_count=0` |
| `inference_ms` | `FLOAT` NOT NULL，CHECK `>= 0` | 单次推理耗时（毫秒） |
| `created_at` | UTC 文本 NOT NULL | 创建时间 |

约束与索引：

- 唯一约束 `uq_detection_capture_model_config (capture_id, model_version, config_hash)`：同一图片相同模型和推理配置只允许一份结果，重跑时复用已有结果。
- 索引 `ix_detection_model_config (model_version, config_hash)` 支持按模型版本及推理配置筛选检测结果。
- 不保存模型中间张量、绘制后的图片或可低成本由 boxes 计算的脚点坐标。
- 检测失败不写入 `detection_result`，不得保存伪造的空数组/0 人结果。

## 5. CapturePacket V1 字段到数据库字段映射

| CapturePacket V1 字段 | 数据库目标 | 处理规则 |
| --- | --- | --- |
| `schema_version` | `photo.schema_version` | 当前固定 `1.0`，校验后保存 |
| `capture_id` | `photo.capture_id` | 主键；重复上传时按幂等规则校验（见 §5.1） |
| `session_id` | `capture_session.session_id`、`photo.session_id` | 查询已有会话，不存在时按 §5.2 创建；确定 `photo` 所属会话 |
| `scene_id` | `capture_session.scene_id` | 校验场景存在；已有会话的 `scene_id` 必须与 packet 一致；photo 不重复存储，联表获取 |
| `device_id` | **不持久化** | 仅做协议校验后忽略；不建 device 表 |
| `camera_id` | `photo.camera_id` | 必须存在且属于该场景（由 photo 触发器校验相机场景=会话场景） |
| `batch_id` | `capture_batch.batch_id`、`photo.batch_id` | 与 `session_id` 组成联合主键/外键，不同会话可复用相同 batch_id |
| `sequence` | `capture_batch.sequence` | 批次首次创建时写入；photo 不重复存储 |
| `source` | `capture_session.source` | 校验已有会话一致；photo 不重复存储 |
| `calibration_id` | `photo.calibration_id` | 可为 null；非空时必须匹配同 `camera_id` 的标定记录；真实手机未标定拍照必须为 null |
| `captured_at` | `photo.captured_at` | 解析 UTC 毫秒时间 |
| `sent_at` | `photo.sent_at` | 解析 UTC 毫秒时间 |
| `source_frame_id` | `photo.source_frame_id` | 可空；保留数据集源帧编号 |
| `source_timestamp` | `photo.source_timestamp` | 可空；WILDTRACK 必须为 null，禁止伪造绝对时间 |
| `image.width` | `photo.width` | 与实际解码 JPEG 尺寸一致校验 |
| `image.height` | `photo.height` | 与实际解码 JPEG 尺寸一致校验 |
| `image.format` | `photo.format` | 必须为 `jpeg` |
| （服务器生成） | `photo.received_at` | 服务端 UTC 接收时间，不信任客户端值 |
| （服务器生成） | `photo.size_bytes` | 实际 JPEG 字节数 |
| （服务器生成） | `photo.sha256` | 分块计算原始 JPEG 的 SHA-256 |
| （服务器生成） | `photo.object_key` | 按 `raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg` 生成 |

`photo` 的 `scene_id`、`source`、`sequence` 从 `capture_session` 与 `capture_batch` 派生，避免冗余不一致；接口响应需要时通过查询返回。

### 5.1 重复与冲突规则（供 Phase 2.3 实现）

- 相同 `capture_id` 且图片 SHA-256、关键元数据一致：按幂等处理，不重复写入。
- 相同 `capture_id` 但图片内容或关键元数据不同：返回明确冲突。
- 同批次同视角出现不同 `capture_id`：`uq_photo_batch_camera` 拒绝，返回冲突。
- 检测结果按 `(capture_id, model_version, config_hash)` 唯一约束复用；配置 hash 必须按确定性 JSON 序列化计算。

### 5.2 Session / Batch 创建机制与 Phase 1 兼容

Phase 1 CapturePacket V1 没有会话开始/结束事件与独立批次声明，因此兼容策略如下（Phase 2.1 仅完成表结构与初始化脚本，Phase 2.3 实现写入流程）：

1. **优先使用服务端初始化配置**（如 `scripts/init_test_data.py` 写入的 `SESSION_WILDTRACK`）：可由配置确定 `session_id`、`scene_id`、`name`、`source`、`expected_camera_ids`、`capture_interval_ms`、`started_at`，这些字段在协议中不可得但配置可得。
2. **缺少会话时由首个合法 CapturePacket 推断创建**：可确定 `session_id`、`scene_id`、`source`、`name`（默认取 `session_id`）、`expected_camera_ids`（初始为 `[camera_id]`）、`status='active'`、`created_at`；无法确定的 `capture_interval_ms`、`started_at`、`ended_at` 必须为 NULL（不得伪造采集生命周期时间）；后续可由初始化配置补全或维持未知。
3. **批次创建**：首个合法 packet 创建 `(session_id, batch_id)`，写入 `sequence`，`expected_camera_ids=NULL`（继承 Session），`scheduled_at=NULL`、`status='pending'`、`completed_at=NULL`、`created_at=服务器时间`。同批次后续 packet 的 `sequence` 必须与已有批次一致，否则按关键元数据冲突处理。
4. **Android App 不需要修改**：仅将接收端 URL 切换到 `POST /api/v1/captures`；协议字段、元数据构造和上传逻辑保持 Phase 1 冻结版本。
5. **跨场景校验**：`scene_id` 与已有会话不一致、或 `camera_id` 不属于该场景时拒绝；由外键与触发器在数据库层兜底。

## 6. WILDTRACK 标定导入

### 6.1 数据集与映射

本地 `datasets/Wildtrack_dataset_full.zip` 为官方归档（6,807,496,358 字节）。归档缺少 Zip64 记录，标准 `unzip` 对部分条目会出现 4GB 偏移警告；本项目已按中央目录偏移修正后把所需标定文件提取到：

```text
datasets/wildtrack/Wildtrack_dataset/calibrations/
├── extrinsic/extr_*.xml
├── intrinsic_original/intr_*.xml
└── intrinsic_zero/intr_*.xml
```

WILDTRACK 视角与 Phase 1 逻辑相机、calibration_id 的映射（与 `apps/simulator/simulator/dataset_manager.py` 的 `WILDTRACK_VIEWS` 及默认 `CAL_{camera_id}_V1` 一致）：

| WILDTRACK 视角 | 归档目录 | Phase 1 `camera_id` | 数据库 `calibration_id` | 内参文件 (`intrinsic_zero`) | 外参文件 (`extrinsic`) |
| --- | --- | --- | --- | --- | --- |
| c2 | `Image_subsets/C2` | `CAM_002` | `CAL_CAM_002_V1` | `intr_CVLab2.xml` | `extr_CVLab2.xml` |
| c5 | `Image_subsets/C5` | `CAM_005` | `CAL_CAM_005_V1` | `intr_IDIAP1.xml` | `extr_IDIAP1.xml` |
| c6 | `Image_subsets/C6` | `CAM_006` | `CAL_CAM_006_V1` | `intr_IDIAP2.xml` | `extr_IDIAP2.xml` |

WILDTRACK 相机命名映射：C1–C4 → CVLab1–CVLab4，C5–C7 → IDIAP1–IDIAP3；viewNum 0–6 对应 C1–C7，因此 c2/c5/c6 为 viewNum 1/4/5。

### 6.2 参数解析与校验

- 解析 `camera_matrix`（3×3 K）、`distortion_coefficients`（intrinsic_zero 全零 5 维）、`rvec`（3 维旋转向量）与 `tvec`（3 维平移向量）。
- 使用 OpenCV `cv2.Rodrigues` 将 `rvec` 转换为 3×3 `rotation_matrix`；校验矩阵维度、数值有限性、旋转矩阵正交性 `R^T R ≈ I` 与 `det(R) ≈ 1`。
- `intrinsic_zero` 畸变系数必须全为 0（WILDTRACK 提供的图像已去畸变）；`intrinsic_original` 不用于去畸变后的图像。
- 图像尺寸：从官方归档 C2/C5/C6 的 PNG 头实际核对为 **1920×1080**。
- Phase 1 Simulator 将 PNG 转 JPEG 时只调用 `Image.open(...).convert("RGB").save(..., format="JPEG", quality=90, optimize=True)`（`apps/simulator/simulator/dataset_manager.py:get_image_path`），无旋转、裁剪或缩放，像素坐标与源 PNG 一致，标定可直接用于输出 JPEG。

### 6.3 WILDTRACK 原生坐标与 CrowdLens 米制坐标

- WILDTRACK README 标注网格公式（米）：`X = -3.0 + 0.025*(positionID % 480)`，`Y = -9.0 + 0.025*(positionID // 480)`；地面 `Z = 0`。
- 标定外参 `translation_vector` 的原生坐标单位为 **厘米**（例如 c2 平移向量约 `(1195.23, -336.51, 2040.54)`，对应相机高度约 20.4 m 的厘米值；用标注框脚点反投影到 Z=0 地面得到的结果与标注网格米制坐标×100一致，如 c2 标注 `(5.65, 14.775)` m 对应反投影约 `(570.8, 1476.9)` cm）。
- 因此转换关系为：`X_m = X_cm / 100`，`Y_m = Y_cm / 100`，`Z_m = Z_cm / 100`；轴方向与原点一致，无翻转或平移。`SCENE_ETH` 世界原点 `(-3, -9)` m、范围 `12m × 36m` 直接对应标注网格。
- 数据库保留外参原生数值并设置 `coordinate_unit='cm'`，在 `world_coordinate_note` 中写明上述转换；完整像素到地面投影验证（含 H 计算、检测框脚点）按 Prompt 留到 Phase 3，本阶段不宣称完成。

### 6.4 导入幂等与防覆盖

`apps/server/database/scripts/import_wildtrack_calibrations.py` 行为：

- 先校验全部源文件与矩阵，再开启数据库写入，避免部分导入。
- 先确认 `CAM_002/005/006` 已存在（由 `init_test_data.py` 创建）；缺失时明确报错并提示初始化。
- 相同 `calibration_id` 且内容一致：跳过（幂等）。
- 相同 `calibration_id` 但内容不同：报错拒绝覆盖历史标定。
- `(camera_id, version)` 已被其他 `calibration_id` 占用：报错。
- 该相机已存在其他 `is_active=1` 标定：报错，不静默停用或覆盖。
- 数据库层另有部分唯一索引与已引用标定更新触发器兜底。

### 6.5 实际导入记录（2026-12-19）

执行命令（从 `apps/server` 目录，默认数据库 `apps/server/data/crowdlens.db`）：

```bash
.venv/bin/alembic upgrade head
.venv/bin/python database/scripts/init_test_data.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
```

实际结果：

```text
基础数据初始化完成: 新增 scene=1 camera=3 session=1 batch=1（已存在项保持不变）
标定导入完成: 新增 3，跳过已存在 0
  新增 CAL_CAM_002_V1
  新增 CAL_CAM_005_V1
  新增 CAL_CAM_006_V1
标定导入完成: 新增 0，跳过已存在 3
  跳过 CAL_CAM_002_V1
  跳过 CAL_CAM_005_V1
  跳过 CAL_CAM_006_V1
```

数据库实际记录（查询 `camera_calibration`）：

| calibration_id | camera_id | version | 图像尺寸 | source | source_file | coordinate_unit | is_active |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `CAL_CAM_002_V1` | `CAM_002` | 1 | 1920×1080 | `WILDTRACK` | `calibrations/intrinsic_zero/intr_CVLab2.xml; calibrations/extrinsic/extr_CVLab2.xml` | `cm` | 1 |
| `CAL_CAM_005_V1` | `CAM_005` | 1 | 1920×1080 | `WILDTRACK` | `calibrations/intrinsic_zero/intr_IDIAP1.xml; calibrations/extrinsic/extr_IDIAP1.xml` | `cm` | 1 |
| `CAL_CAM_006_V1` | `CAM_006` | 1 | 1920×1080 | `WILDTRACK` | `calibrations/intrinsic_zero/intr_IDIAP2.xml; calibrations/extrinsic/extr_IDIAP2.xml` | `cm` | 1 |

代表性数值（完整矩阵/向量以数据库和源 XML 为准）：

- `CAL_CAM_002_V1` K 主对角 `(1707.2668, 1719.0409)`，主点 `(978.1307, 417.0192)`；tvec `(1195.2312, -336.5145, 2040.5396)` cm。
- `CAL_CAM_005_V1` K 主对角 `(1708.6573, 1737.1904)`，主点 `(936.0922, 465.1824)`；tvec `(836.6625, 85.8684, 600.2881)` cm。
- `CAL_CAM_006_V1` K 主对角 `(1742.9778, 1746.0140)`，主点 `(1001.0739, 362.4326)`；tvec `(-338.5533, 62.8766, 1044.0945)` cm。

## 7. 索引与查询覆盖

| 查询场景 | 使用索引/约束 |
| --- | --- |
| 按场景查逻辑相机 | `ix_camera_scene_id` |
| 按场景查会话 | `ix_capture_session_scene_id` |
| 按会话查批次并按顺序排序 | `capture_batch` 主键 `(session_id, batch_id)`、`ix_capture_batch_session_sequence` |
| 按会话+批次查图片 | `photo` 唯一索引 `uq_photo_batch_camera (session_id, batch_id, camera_id)` 最左前缀 |
| 按逻辑相机+时间查图片 | `ix_photo_camera_captured_at (camera_id, captured_at)` |
| 按采集时间范围查图片 | `ix_photo_captured_at (captured_at)` |
| 按 capture_id 查检测结果 | `uq_detection_capture_model_config (capture_id, ...)` 最左前缀 |
| 按模型版本/配置筛选检测结果 | `ix_detection_model_config (model_version, config_hash)` |
| 同批次同视角唯一性 | `uq_photo_batch_camera` |
| 同一相机唯一有效标定 | 部分唯一索引 `uq_camera_calibration_active_camera` |

没有重复建立被唯一约束/唯一索引完全覆盖的普通索引。

## 8. 已知限制与后续接入

- SQLite 是单写者模型；当前阶段使用 WAL + busy_timeout，后续多进程/异步 Worker 并发写入时需要控制写事务长度，必要时再评估数据库升级。
- 阶段 2.1 未实现 CapturePacket 校验、上传 API、MinIO 对象存储、检测引擎与 Session/Batch 自动创建流程；这些属于 Phase 2.2/2.3。
- `alarm_threshold` 在初始化脚本中写入示例值 30，属于测试/演示数据，正式场景配置前应确认实际阈值。
- `world_coordinate_note`、`distortion_note`、`preprocessing_note` 以文本记录来源约定，不参与自动投影计算。
- WILDTRACK 归档缺少 Zip64 记录，标准解压工具可能报错或需要修正偏移；标定导入脚本要求本地已提取真实 `calibrations` 目录，缺失时会明确失败，不使用伪造矩阵。


## 9. Phase 3 融合与告警表扩展（迁移 0002）

迁移脚本：`apps/server/database/migrations/versions/0002_phase3_fusion.py`；DDL 快照 `apps/server/database/sql/schema.sql` 已同步。

### 9.1 场景与相机融合配置字段

| 表 | 字段 | 类型/约束 | 说明 |
| --- | --- | --- | --- |
| `scene` | `grid_resolution_m` | `FLOAT` NOT NULL，默认 0.5 | 融合密度网格边长（米），接口校验 `> 0` 且 `<= 10` |
| `scene` | `regions` | `JSON` NULL | 场景统计区域列表 `[{region_id, name, polygon: [[x_m, y_m], ...]}]`，坐标与场景世界坐标一致 |
| `camera` | `install_position` | `JSON` NULL | 安装位置 `[x_m, y_m, z_m]` |
| `camera` | `pose` | `JSON` NULL | 安装姿态 `{yaw_deg, pitch_deg, roll_deg}` |
| `camera` | `fov_deg` | `FLOAT` NULL | 水平视场角（度），接口校验 `0 < fov <= 180` |
| `camera` | `visible_polygon` | `JSON` NULL | 可见地面多边形 `[[x_m, y_m], ...]` |

SQLite 通过 `ALTER TABLE ADD COLUMN` 增加字段，数值范围与多边形合法性由接口层校验；`regions` 不再单独建表（延续取消 `scene_region` 表的决策），区域为场景维度的小型配置列表。

### 9.2 fusion_result

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `fusion_id` | `VARCHAR(36)` PK | UUID |
| `scene_id` | `VARCHAR(64)` NOT NULL，FK → `scene.scene_id` | 所属场景 |
| `session_id` / `batch_id` | `VARCHAR(64)` NOT NULL，联合 FK → `capture_batch(session_id, batch_id)` | 被融合的同步批次 |
| `algorithm_version` | `VARCHAR(32)` NOT NULL | 融合算法版本（当前 `0.1.0`） |
| `config_hash` | `VARCHAR(64)` NOT NULL | 融合输入配置摘要（场景、标定、观测与选项） |
| `options` | `JSON` NOT NULL | 融合选项（匹配距离、最低置信度、高斯核尺度、网格分辨率覆盖） |
| `person_count` | `INTEGER` NOT NULL，CHECK `>= 0` 且等于 `fused_positions` 数组长度 | 去重后融合人数 |
| `fused_positions` | `JSON` NOT NULL，数组 | 去重后人员位置 `[{x_m, y_m, confidence, camera_ids, capture_ids}]` |
| `density_grid` | `JSON` NOT NULL，对象 | 俯视密度网格 `{origin_x_m, origin_y_m, rows, cols, cell_size_m, unit, values}`，`values[row][col]` 单位人/m² |
| `coverage_mask` | `JSON` NOT NULL，二维布尔数组 | 有效地面覆盖掩码，形状与密度网格一致 |
| `region_stats` | `JSON` NOT NULL，数组 | 区域人数、面积与平均密度 |
| `metadata` | `JSON` NOT NULL，对象 | 有效/无效视角、检测数量、投影/丢弃数量、警告与耗时等 |
| `created_at` | UTC 文本 NOT NULL | 创建时间 |

约束：`UNIQUE (session_id, batch_id, algorithm_version, config_hash)`；索引 `ix_fusion_scene_created_at (scene_id, created_at)`、`ix_fusion_session_batch (session_id, batch_id)`。同一配置再次融合直接复用已有结果；`force=true` 时重算并覆盖同一配置记录（保持 `fusion_id` 不变），标定或场景配置变化会产生新的 `config_hash` 并保存为新记录。

### 9.3 alarm

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `alarm_id` | `VARCHAR(36)` PK | UUID |
| `scene_id` | `VARCHAR(64)` NOT NULL，FK → `scene.scene_id` | 所属场景 |
| `session_id` / `batch_id` | `VARCHAR(64)` NOT NULL，联合 FK → `capture_batch` | 触发批次 |
| `fusion_id` | `VARCHAR(36)` NOT NULL，FK → `fusion_result.fusion_id`，UNIQUE | 触发告警的融合结果，同一融合结果最多一条告警 |
| `threshold` | `INTEGER` NOT NULL，CHECK `>= 0` | 触发时场景阈值 |
| `person_count` | `INTEGER` NOT NULL，CHECK `>= 0` | 触发时融合人数 |
| `level` | `VARCHAR(16)` NOT NULL，CHECK `IN ('warning','critical')` | 超过阈值 `warning`；达到阈值 1.5 倍及以上 `critical` |
| `message` | `TEXT` NOT NULL | 告警说明 |
| `status` | `VARCHAR(16)` NOT NULL，CHECK `IN ('active','acknowledged')` | 告警状态 |
| `created_at` | UTC 文本 NOT NULL | 产生时间 |
| `acknowledged_at` | UTC 文本 NULL | 确认时间 |
| `acknowledge_note` | `TEXT` NULL | 确认说明 |

索引：`ix_alarm_scene_status_created_at (scene_id, status, created_at)`。告警判定规则：`person_count > alarm_threshold` 时产生；场景 `alarm_threshold` 为 NULL 时不告警。告警创建在融合结果持久化事务内完成，MQTT 通知在事务提交后发布。
