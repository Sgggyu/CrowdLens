# CrowdLens Server API 业务接口文档（Phase 2.3）

> 适用版本：Phase 2.3 Storage & Integration
> 服务地址：`http://<PC-LAN-IP>:8001`（默认端口 8001，可用 uvicorn `--port` 调整）
> 交互式文档：<http://localhost:8001/docs>，OpenAPI JSON：<http://localhost:8001/openapi.json>
> 模块说明：[apps/server/README.md](../../apps/server/README.md)；阶段报告：[docs/stages/phase-02-3.md](../stages/phase-02-3.md)

## 1. 业务背景：Server 在整个系统里做什么

CrowdLens 的系统链路是：

```text
Simulator / Android Edge（模拟或相机拍照）
        │  HTTP multipart: image + CapturePacket V1 metadata
        ▼
CrowdLens Server（本服务）
        ├── 校验元数据与 JPEG 内容
        ├── 原图写入 MinIO（私有 Bucket）
        ├── 图片元数据写入 SQLite（photo）
        ├── 自动调用 YOLOv8n 单图检测并写入 detection_result
        └── 对外提供场景/相机/标定/会话管理与查询 API
        ▼
CrowdLens Studio（Vue Demo）读取接口并展示检测框与数据库写入记录
```

核心业务规则：

1. **逻辑视角与物理设备分离**：数据库与接口只管理逻辑相机 `camera_id`（如 `CAM_002`）；手机物理设备 `device_id` 仅随上传包校验，不建表、不做设备管理。
2. **场景是空间统计单位**：`scene` 保存坐标系原点、范围（米）与一个可选人数告警阈值 `alarm_threshold`。
3. **标定按版本管理**：`camera_calibration` 归属逻辑相机，同一相机最多一个有效版本（`is_active=true`）；被历史图片引用的标定禁止删除或覆盖几何参数，需要新建版本。
4. **采集会话与批次**：`capture_session` 描述一次采集任务（来源、预期视角列表）；`capture_batch` 描述一次同步采集（批次号、顺序号、预期视角）。上传接口在会话/批次不存在时按兼容性策略自动创建，已存在则校验一致性。
5. **原图与检测结果分离**：图片接收成功与算法检测成功是两个状态；检测失败不会删除已持久化的原图，也不会把失败写成 0 人。
6. **推理参数固定在服务层**：单图检测统一使用服务层默认 `InferenceConfig`（当前为 YOLOv8n `confidence=0.40` 等），API 不对外开放参数覆盖；`config_hash` 由服务层计算用于追溯与结果复用。

## 2. 数据表与接口概念对照

| 表 | 业务含义 | 主要接口 |
| --- | --- | --- |
| `scene` | 场景与空间范围 | `/api/v1/scenes` |
| `camera` | 场景下的逻辑视角 | `/api/v1/cameras` |
| `camera_calibration` | 视角标定参数与版本 | `/api/v1/cameras/{camera_id}/calibrations`、`/api/v1/calibrations/{calibration_id}` |
| `capture_session` | 采集会话 | `/api/v1/sessions` |
| `capture_batch` | 同步批次 | `/api/v1/sessions/{session_id}/batches`（上传自动创建） |
| `photo` | 图片元数据与原图对象 Key | `/api/v1/captures`（上传写入）及图片查询接口 |
| `detection_result` | 单图检测框、人数、模型与配置 | `/api/v1/captures/{capture_id}/detections`、`/api/v1/detections` |

## 3. 通用约定

### 3.1 响应与错误格式

成功响应直接返回业务 JSON（HTTP 200/201），时间使用 UTC 毫秒级 ISO-8601（如 `2026-12-21T02:57:20.836Z`）。

错误统一返回：

```json
{
  "code": "capture_conflict",
  "detail": "capture_id xxx 已存在但图片内容或关键元数据不一致",
  "path": "/api/v1/captures"
}
```

常见 HTTP 状态码：`400/422` 参数或业务校验失败、`404` 资源不存在、`409` 业务冲突、`413` 图片超过大小限制、`500` 服务内部错误、`503` 对象存储或检测模型不可用。

### 3.2 常用错误码

| code | 说明 |
| --- | --- |
| `not_found` | 场景/相机/标定/会话/批次/图片不存在 |
| `conflict` | 重复创建、引用中不可删除等通用冲突 |
| `invalid_metadata` / `invalid_identifier` | CapturePacket V1 Schema 校验失败或标识符包含非法字符 |
| `invalid_image` / `empty_image` / `image_too_large` | JPEG 内容非法、为空、超过大小或像素限制 |
| `image_metadata_mismatch` | `metadata.image` 与 JPEG 实际尺寸/格式不一致 |
| `scene_not_found` / `camera_not_found` | 上传包中的场景或相机未在数据库注册 |
| `camera_scene_mismatch` | 相机不属于上传包声明的场景 |
| `calibration_not_found` / `calibration_camera_mismatch` | 标定不存在或不属于该相机 |
| `capture_conflict` | 相同 `capture_id` 但图片内容或关键元数据不同 |
| `batch_camera_conflict` | 同会话同批次同视角已存在另一张图片 |
| `storage_unavailable` | MinIO 不可用或对象读写失败 |
| `persistence_failed` | SQLite 写入失败（已补偿删除刚写入的对象） |
| `detection_unavailable` | 检测依赖或权重不可用 |
| `detection_failed` / `detection_persistence_failed` | 推理失败或检测结果入库失败（原图保留） |

### 3.3 鉴权说明

当前阶段为受控局域网实验用途，接口无登录鉴权、CORS 允许任意来源；不要暴露到公网。生产鉴权与 HTTPS 不在 Phase 2.3 范围。

## 4. 场景管理（Scene）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/scenes` | 列出全部场景 |
| POST | `/api/v1/scenes` | 创建场景 |
| GET | `/api/v1/scenes/{scene_id}` | 查询场景详情 |
| PATCH | `/api/v1/scenes/{scene_id}` | 更新场景字段 |
| DELETE | `/api/v1/scenes/{scene_id}` | 删除场景（仍被相机或会话引用时返回 409） |

创建示例：

```bash
curl -X POST http://127.0.0.1:8001/api/v1/scenes \
  -H 'Content-Type: application/json' \
  -d '{
    "scene_id": "SCENE_LAB",
    "name": "实验室测试场景",
    "description": "课程演示场景",
    "world_origin_x_m": 0,
    "world_origin_y_m": 0,
    "width_m": 12,
    "height_m": 36,
    "alarm_threshold": 30
  }'
```

响应字段：`scene_id`、`name`、`description`、`world_origin_x_m`、`world_origin_y_m`、`coordinate_unit`（固定 `m`）、`width_m`、`height_m`、`alarm_threshold`、`created_at`、`updated_at`。

## 5. 逻辑相机与标定（Camera / Calibration）

### 5.1 相机接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/cameras?scene_id=` | 列出逻辑相机，可按场景过滤 |
| POST | `/api/v1/cameras` | 创建逻辑相机（场景必须存在） |
| GET | `/api/v1/cameras/{camera_id}` | 查询相机详情 |
| PATCH | `/api/v1/cameras/{camera_id}` | 更新 `name` / `enabled` |
| DELETE | `/api/v1/cameras/{camera_id}` | 删除相机（仍被标定或图片引用时返回 409） |

创建示例：

```bash
curl -X POST http://127.0.0.1:8001/api/v1/cameras \
  -H 'Content-Type: application/json' \
  -d '{"camera_id":"CAM_001","scene_id":"SCENE_LAB","name":"入口视角","enabled":true}'
```

### 5.2 标定接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/cameras/{camera_id}/calibrations?active_only=false` | 列出版本化标定 |
| POST | `/api/v1/cameras/{camera_id}/calibrations` | 新增标定版本（`version` 不填自动递增） |
| GET | `/api/v1/calibrations/{calibration_id}` | 查询标定详情 |
| PATCH | `/api/v1/calibrations/{calibration_id}` | 仅更新来源/说明字段；几何参数不可覆盖 |
| POST | `/api/v1/calibrations/{calibration_id}/activate` | 设为该相机唯一有效标定（自动取消旧版本 active） |
| DELETE | `/api/v1/calibrations/{calibration_id}` | 删除未被历史图片引用的标定 |

创建请求体字段：`calibration_id`、可选 `version`、`image_width`、`image_height`、`intrinsic_matrix`（3×3）、`distortion_coeffs`、`rotation_matrix`（3×3）、`translation_vector`（长度 3）、可选 `homography_matrix`（3×3）、`source`、`source_file`、`coordinate_unit`、`world_coordinate_note`、`distortion_note`、`preprocessing_note`、`is_active`。

> 说明：真实手机未标定拍照时 `calibration_id` 可为空，不得套用 WILDTRACK 标定；模拟模式保留 Simulator 下发的 `calibration_id`。

## 6. 采集会话与同步批次（Session / Batch）

### 6.1 会话接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/sessions?scene_id=` | 列出采集会话 |
| POST | `/api/v1/sessions` | 创建采集会话 |
| GET | `/api/v1/sessions/{session_id}` | 查询会话详情 |
| PATCH | `/api/v1/sessions/{session_id}` | 更新名称、预期视角、间隔或状态（`active` / `ended`） |
| DELETE | `/api/v1/sessions/{session_id}` | 删除尚无批次的会话 |

创建字段：`session_id`、`scene_id`、`name`、`source`（`simulation` 或 `camera`）、`expected_camera_ids`（非空且相机必须属于该场景）、可选 `capture_interval_ms`、`status`、`started_at`、`ended_at`。

### 6.2 批次接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/sessions/{session_id}/batches` | 列出会话下全部批次及完整性 |
| GET | `/api/v1/sessions/{session_id}/batches/{batch_id}` | 查询批次详情、图片列表、缺失视角 |

批次由上传接口自动创建或在已有批次上追加图片；批次响应包含：

- `expected_camera_ids`：批次覆盖的预期视角（批次未单独指定时继承会话配置）
- `received_camera_ids` / `missing_camera_ids`
- `complete`：预期视角是否全部到齐
- `status`：`pending` 或 `complete`
- 详情接口额外返回 `photos` 列表

### 6.3 上传时的兼容性策略

- 场景与逻辑相机必须已通过接口或初始化脚本存在，且相机归属场景一致。
- `session_id` 不存在时自动创建：使用上传包的 `scene_id`、`source`，`expected_camera_ids=[camera_id]`，`status=active`。
- 已有会话要求场景、来源一致，且 `camera_id` 在 `expected_camera_ids` 中。
- `batch_id` 不存在时自动创建（`sequence` 取上传包 `sequence`）；已有批次要求 `sequence` 一致，且相机在批次预期视角内。
- 同会话同批次同视角只允许一张图片，重复时返回 `batch_camera_conflict`。

## 7. 图片上传（Capture）

`POST /api/v1/captures`，`multipart/form-data`，字段固定为：

- `image`：原始 JPEG 二进制文件
- `metadata`：CapturePacket V1 JSON 字符串（Schema 见 `packages/contracts/capture.schema.json`）

请求示例：

```bash
curl -X POST http://127.0.0.1:8001/api/v1/captures \
  -F "image=@frame.jpg;type=image/jpeg" \
  -F 'metadata={
    "schema_version":"1.0",
    "capture_id":"550e8400-e29b-41d4-a716-446655440000",
    "session_id":"SESSION_LAB",
    "scene_id":"SCENE_LAB",
    "device_id":"EDGE_001",
    "camera_id":"CAM_001",
    "batch_id":"BATCH_0001",
    "sequence":1,
    "source":"simulation",
    "calibration_id":"CAL_CAM_001_V1",
    "captured_at":"2026-12-21T02:57:20.000Z",
    "sent_at":"2026-12-21T02:57:20.100Z",
    "source_frame_id":"00000001",
    "source_timestamp":null,
    "image":{"width":1920,"height":1080,"format":"jpeg"}
  }'
```

处理流程：

1. 校验 CapturePacket V1 Schema 与路径安全标识符；
2. 流式读取 JPEG（默认上限 20 MB、4000 万像素），分块计算 SHA-256，校验实际 JPEG 内容与尺寸；
3. 校验场景、相机、标定引用及会话/批次兼容性；
4. 写入 MinIO 私有 Bucket，Object Key 固定为 `raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg`；
5. 写入 `photo` 并刷新批次完整性；
6. 按配置自动调用单图检测（环境变量 `CROWDLENS_AUTO_DETECT`，默认开启），检测失败不影响图片接收成功。

成功响应示例：

```json
{
  "capture_id": "550e8400-e29b-41d4-a716-446655440000",
  "accepted": true,
  "received_at": "2026-12-21T02:57:20.836Z",
  "image_bytes": 378295,
  "sha256": "a58efa935a876e4f179c1cd2586803e1119c34a947e9615e472d6fc44f808ff7",
  "duplicate": false,
  "photo": { "...": "photo 元数据，字段同 GET /api/v1/captures/{capture_id}" },
  "detection_status": "ok",
  "detection": { "...": "detection_result 记录，含 boxes / person_count 等" }
}
```

幂等与冲突：

- 相同 `capture_id` 且图片 SHA-256、会话、批次、相机、标定一致：返回 `duplicate: true`，不重复写库。
- 相同 `capture_id` 但内容或关键元数据不同：返回 `409 capture_conflict`。
- 自动检测失败时 `detection_status` 为 `failed`，并带 `detection_error`；可用下方检测接口重试。

## 8. 图片查询与访问

### 8.1 查询列表

`GET /api/v1/captures`

查询参数：`scene_id`、`camera_id`、`session_id`、`batch_id`、`start_time`、`end_time`（带时区 ISO 时间）、`page`（默认 1）、`page_size`（默认 20，最大 200）。

响应：`items`（图片元数据数组）、`total`、`page`、`page_size`。

### 8.2 查询单张图片

`GET /api/v1/captures/{capture_id}`

返回字段：`capture_id`、`session_id`、`batch_id`、`camera_id`、`calibration_id`、`captured_at`、`sent_at`、`received_at`、`source_frame_id`、`source_timestamp`、`image`（width/height/format）、`object_key`、`size_bytes`、`sha256`、`schema_version`。

### 8.3 获取原图

`GET /api/v1/captures/{capture_id}/image`

- 默认直接流式返回 `image/jpeg` 原图二进制，不重复压缩；
- `?presigned=true` 时返回短时效预签名地址 JSON：`{"capture_id","url","expires_seconds"}`（默认 300 秒，不在数据库持久化 URL）。

## 9. 单图检测（Detection）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/captures/{capture_id}/detections` | 触发或复用该图片的单图检测 |
| GET | `/api/v1/captures/{capture_id}/detections?model_version=&config_hash=` | 查询单张图片的检测结果 |
| GET | `/api/v1/detections?capture_id=&session_id=&batch_id=&model_version=&config_hash=&page=&page_size=` | 按模型版本/推理配置/批次筛选检测结果 |

业务规则：

- 推理参数固定在服务层默认配置，接口不接收覆盖参数；
- 同一 `capture_id + model_version + config_hash` 已有结果时直接复用返回（`reused: true`），不重复加载/执行推理；
- 检测结果字段：`detection_id`、`capture_id`、`model_version`、`config_hash`、`inference_config`、`boxes`（`x1/y1/x2/y2/confidence`，原图像素坐标）、`person_count`、`inference_ms`、`created_at`；
- 检测失败返回明确错误，不写 0 人结果，不删除原图。

## 10. 服务健康检查

`GET /api/v1/health`

```json
{
  "status": "ok",
  "database": "ok",
  "storage_bucket": "crowdlens-raw",
  "process_rss_mb": 712.5,
  "process_peak_rss_mb": 804.2
}
```

## 11. 典型业务流程（curl 顺序）

```bash
# 1. 创建场景、相机、会话（已存在时可跳过）
curl -X POST http://127.0.0.1:8001/api/v1/scenes -H 'Content-Type: application/json' \
  -d '{"scene_id":"SCENE_LAB","name":"实验室","width_m":12,"height_m":36}'
curl -X POST http://127.0.0.1:8001/api/v1/cameras -H 'Content-Type: application/json' \
  -d '{"camera_id":"CAM_001","scene_id":"SCENE_LAB","name":"入口"}'
curl -X POST http://127.0.0.1:8001/api/v1/sessions -H 'Content-Type: application/json' \
  -d '{"session_id":"SESSION_LAB","scene_id":"SCENE_LAB","name":"测试会话","source":"camera","expected_camera_ids":["CAM_001"]}'

# 2. 上传图片（见第 7 节 multipart 示例），响应中会带 detection 与 capture_id

# 3. 查询最近图片与检测结果
curl 'http://127.0.0.1:8001/api/v1/captures?page=1&page_size=10'
curl 'http://127.0.0.1:8001/api/v1/detections?page=1&page_size=10'
```

## 12. 与 Phase 1 的对接说明

- Android Edge 从 Simulator 测试接收地址切换到正式上传地址即可：
  - 阶段一：`http://<PC-IP>:8000/api/v1/test/uploads`
  - 阶段二：`http://<PC-IP>:8001/api/v1/captures`
  采集、元数据构造与上传代码无需修改。
- 模拟模式需保证 Simulator 的视角 `cameras` 已注册到 Server（例如 WILDTRACK 的 `SCENE_ETH`、`CAM_002/005/006`、`SESSION_WILDTRACK` 及对应标定已由初始化脚本导入）。
- 真实手机拍照使用 `calibration_id=null`、`source=camera`；若相机/会话未注册，需先用接口或脚本创建相机，会话和批次可随首次上传自动创建。
