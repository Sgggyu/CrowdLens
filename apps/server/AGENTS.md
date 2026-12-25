# CrowdLens Server 模块说明（Phase 2.3 + Phase 3）

本目录包含 CrowdLens 正式 Server：SQLite 数据库模型与迁移、MinIO 对象存储、FastAPI 接口层、业务服务层、WILDTRACK 标定导入脚本、联调脚本与测试。Phase 2.3 Storage & Integration 与 Phase 3 多视角融合均已交付。

## 文件职责

| 路径 | 职责 |
| --- | --- |
| `config.py` | 项目路径、数据库/MinIO/上传限制/自动检测/权重的环境变量配置 |
| `time_utils.py` | UTC 时间获取、毫秒级 ISO-8601 格式化与解析 |
| `main.py` | FastAPI 应用入口、生命周期（数据库检查/Bucket 初始化）、CORS、统一错误处理、Studio 静态挂载 |
| `database/base.py` | ORM `Base`、带 PRAGMA 的 SQLite Engine 与 Session 工厂 |
| `database/types.py` | `UTCDateTime` 自定义列类型（VARCHAR(24) 保存 UTC 毫秒字符串） |
| `database/models/*.py` | 九张表 ORM 模型（Phase 2 七张 + Phase 3 `fusion_result`/`alarm`） |
| `storage/base.py` | 对象存储接口 `ObjectStorage` 与 `ObjectStorageError` |
| `storage/minio_storage.py` | MinIO Bucket、上传、分块读取、存在性、删除与预签名 URL 实现 |
| `repository/*.py` | 各表 SQLAlchemy 数据访问函数（含 `fusion_repository`、`alarm_repository`） |
| `service/errors.py` | `ServiceError` 与快捷构造 |
| `service/presenters.py` | ORM 到 API 响应字典序列化 |
| `service/scene_service.py` | 场景 CRUD 与引用保护 |
| `service/camera_service.py` | 逻辑相机 CRUD 与引用保护 |
| `service/calibration_service.py` | 标定版本新增、激活切换、说明更新与引用保护 |
| `service/session_service.py` | 采集会话 CRUD 与生命周期 |
| `service/capture_validation.py` | CapturePacket V1 校验、标识符校验、JPEG 流式校验与 SHA-256 |
| `service/capture_service.py` | 会话/批次兼容处理、MinIO + SQLite 写入、幂等/冲突、补偿与批次完成状态 |
| `service/capture_query_service.py` | 图片分页与详情查询 |
| `service/batch_service.py` | 同步批次查询与完整性计算 |
| `service/detection_service.py` | 检测引擎懒加载、环境变量配置推理、结果复用与持久化、结果查询 |
| `service/fusion_service.py` | 批次融合输入组装、融合结果复用/重算、告警生成、MQTT/SSE 通知与后台任务 |
| `service/alarm_service.py` | 告警分页查询、状态统计与确认 |
| `service/analytics_service.py` | 场景/会话批次趋势与融合/告警汇总 |
| `service/task_queue.py` | 进程内后台任务队列与任务状态管理 |
| `service/mqtt_publisher.py` | 服务端 MQTT 结果通知发布（Broker 不可用不影响业务） |
| `service/event_bus.py` | 应用内 SSE 事件广播 |
| `api/dependencies.py` | 请求级数据库会话与存储/检测服务依赖注入 |
| `api/schemas/*.py` | 场景、相机、标定、会话请求校验模型 |
| `api/*_routes.py` | 场景、相机/标定、会话/批次、图片采集、检测、融合/SSE、告警/趋势、健康检查路由 |
| `database/migrations/` | Alembic 迁移环境、`0001_initial_schema` 与 `0002_phase3_fusion` |
| `database/sql/schema.sql` | 与迁移一致的手写 SQLite DDL 快照 |
| `database/scripts/init_test_data.py` | 初始化 `SCENE_ETH`、`CAM_002/005/006`、`SESSION_WILDTRACK` 与示例批次 |
| `database/scripts/import_wildtrack_calibrations.py` | 解析真实 WILDTRACK 标定并幂等导入，拒绝覆盖冲突 |
| `scripts/verify_phase23_simulator.py` | 从 Simulator 拉取 30 张图上传 Server 并校验完整链路 |
| `scripts/verify_phase3_fusion.py` | 触发 WILDTRACK 批次融合并与标注对比人数/定位误差 |
| `tests/` | 数据库测试与接口测试（内存存储/假引擎夹具） |

## 约束

- 正式数据库为 SQLite 3；连接由 `create_database_engine` 统一开启 `PRAGMA foreign_keys=ON`、WAL 与 busy_timeout，禁止绕过该工厂直接建连。
- 上传契约沿用 CapturePacket V1；禁止为后端表结构修改 Edge 采集/元数据/上传逻辑，禁止新增 Android 必须提供的字段。
- 原图只存 MinIO，数据库只存对象 Key 与元数据；对象 Key 固定 `raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg`。
- 推理参数固定在服务层 `InferenceConfig`，API 不对外开放覆盖；检测失败不得删除原图或写成 0 人。
- Phase 3 融合/告警已完成，Phase 5 容错恢复与 Redis 队列尚未实现；融合任务当前为进程内 `TaskQueue` 单 Worker 串行执行，替换队列时保持融合/告警接口不变。
- 告警判定 `person_count > scene.alarm_threshold`（达到 1.5 倍为 critical）；MQTT 通知在数据库事务提交后发布，Broker 不可用不得阻塞业务接口。
- 修改表结构必须同时更新 ORM 模型、Alembic 迁移、`database/sql/schema.sql` 与数据库设计文档，并运行全部测试。
- 代码与注释遵循根目录 `代码风格约束.md`；修改后同步更新 `README.md`、`docs/api/server-api.md` 与阶段记录。
