# CrowdLens Server 模块说明（Phase 2.1）

本目录从 Phase 2.1 开始建设，当前只包含数据库设计、ORM、Alembic 迁移、标定导入与测试数据脚本。Phase 2.2 Detection Engine 与 Phase 2.3 正式上传 API / MinIO 尚未实施。

## 文件职责

| 路径 | 职责 |
| --- | --- |
| `crowdlens_server/config.py` | 项目路径、默认 SQLite 文件地址与环境变量 `CROWDLENS_DATABASE_URL` 解析 |
| `crowdlens_server/time_utils.py` | UTC 时间获取、毫秒级 ISO-8601 格式化与解析 |
| `crowdlens_server/database/base.py` | ORM `Base`、带 PRAGMA 的 SQLite Engine 与 Session 工厂 |
| `crowdlens_server/database/types.py` | `UTCDateTime` 自定义列类型（VARCHAR(24) 保存 UTC 毫秒字符串） |
| `crowdlens_server/database/models/scene.py` | 场景表 `Scene` |
| `crowdlens_server/database/models/camera.py` | 逻辑相机表 `Camera`（无物理设备字段） |
| `crowdlens_server/database/models/calibration.py` | 版本化标定表 `CameraCalibration` |
| `crowdlens_server/database/models/capture.py` | 采集会话、同步批次、原始图片元数据 ORM |
| `crowdlens_server/database/models/detection.py` | 单图检测结果表 `DetectionResult` |
| `migrations/` | Alembic 迁移环境与 `0001_initial_schema` |
| `sql/schema.sql` | 与迁移一致的手写 SQLite DDL 快照 |
| `scripts/init_test_data.py` | 初始化 `SCENE_ETH`、`CAM_002/005/006`、`SESSION_WILDTRACK` 与示例批次 |
| `scripts/import_wildtrack_calibrations.py` | 解析真实 WILDTRACK 标定并幂等导入，拒绝覆盖冲突 |
| `tests/` | 迁移/DDL 一致性、数据库约束、标定导入与脚本测试 |

## 约束

- 正式数据库为 SQLite 3；连接由 `create_database_engine` 统一开启 `PRAGMA foreign_keys=ON`、WAL 与 busy_timeout，禁止绕过该工厂直接建连。
- 当前阶段不得提前实现 Detection Engine（2.2）、上传 API、MinIO、Redis 或前端接口。
- 修改表结构必须同时更新 ORM 模型、Alembic 迁移、`sql/schema.sql` 与数据库设计文档，并运行全部测试。
- 代码与注释遵循根目录 `代码风格约束.md`。
