# Phase 2.1 — Database Design Review Gate 1 报告

记录日期：2026-12-19

## 实施范围

本阶段只执行 Phase 2.1 Database Design，已完成：

- 将项目负责人 2026-12-19 确认的决策同步到 `AGENTS.md` 与 `apps/server/Prompt.md`：正式数据库改为 SQLite 3（SQLAlchemy + Alembic，开启外键、WAL、busy_timeout）；Server 只管理逻辑相机，无 `device`/`scene_region` 表，场景为最小告警单位（单一 `alarm_threshold`）；Phase 2 细分为 2.1/2.2/2.3 并逐段人工 Review Gate；Prompt 第 15 节 MinIO/FastAPI/Redis 独立学习 Demo 跳过。
- 完成七张核心业务表 `scene`、`camera`、`camera_calibration`、`capture_session`、`capture_batch`、`photo`、`detection_result` 的设计、字段字典、ER 图、CapturePacket V1 字段映射、SQLite DDL、SQLAlchemy ORM 与 Alembic 迁移。
- 完成真实 WILDTRACK C2/C5/C6 标定文件解析、导入与数据库记录；完成测试数据初始化脚本、PyMySQL 替代版 `sqlite3`/SQLAlchemy/Alembic 独立学习 Demo、自动测试。

未实施（按阶段隔离要求不提前做）：Phase 2.2 Detection Engine、Phase 2.3 正式上传 API / MinIO / 查询接口 / Phase 1 真实联调，以及 `fusion_result`、`density_grid`、`alarm` 后续表。不声称已完成 Phase 2.2/2.3 的任何功能。

## 文件清单

### 修改的已有文件

| 文件 | 修改内容 |
| --- | --- |
| `AGENTS.md` | 数据库改为 SQLite；Phase 2 目标/表清单/约束/验收改为 2.1/2.2/2.3 拆分；取消 device/scene_region；Detection Engine 归入 Phase 2；同步 WILDTRACK 标定与坐标约定；更新里程碑 |
| `apps/server/Prompt.md` | 原 `apps/Server/Prompt.md` 移入正式 server 目录（统一小写路径）；同步 SQLite 决策、Demo A 改为 sqlite3、第 15 节标注跳过及剩余 MySQL 措辞 |
| `.gitignore` | 忽略本地 `apps/server/data/`（SQLite 数据库文件不提交） |
| `README.md` | 增加 Phase 2.1 模块链接、启动/迁移/导入/测试命令与目录说明 |

### 新增文件

| 文件 | 职责 |
| --- | --- |
| `apps/server/config.py` | 项目路径、默认 SQLite 地址、环境变量 `CROWDLENS_DATABASE_URL` |
| `apps/server/time_utils.py` | UTC 时间获取、毫秒 ISO-8601 格式化与解析 |
| `apps/server/database/base.py` | ORM `Base`、SQLite Engine（PRAGMA 外键/WAL/busy_timeout）、Session 工厂 |
| `apps/server/database/types.py` | `UTCDateTime` 自定义列类型（`VARCHAR(24)` UTC 毫秒字符串） |
| `apps/server/database/models/scene.py` | `Scene` ORM |
| `apps/server/database/models/camera.py` | `Camera` ORM |
| `apps/server/database/models/calibration.py` | `CameraCalibration` ORM，含部分唯一索引定义 |
| `apps/server/database/models/capture.py` | `CaptureSession`、`CaptureBatch`、`Photo` ORM |
| `apps/server/database/models/detection.py` | `DetectionResult` ORM |
| `apps/server/database/migrations/env.py`、`script.py.mako`、`alembic.ini` | Alembic 迁移环境与配置 |
| `apps/server/database/migrations/versions/0001_initial_schema.py` | 初始迁移：七张表、索引、约束、三个触发器及回滚 |
| `apps/server/database/sql/schema.sql` | 与迁移一致的 SQLite 物理 DDL 快照 |
| `apps/server/database/scripts/init_test_data.py` | 初始化 `SCENE_ETH`、`CAM_002/005/006`、`SESSION_WILDTRACK`、示例批次 |
| `apps/server/database/scripts/import_wildtrack_calibrations.py` | 解析真实 WILDTRACK 标定并幂等导入，冲突拒绝覆盖 |
| `apps/server/tests/conftest.py`、`support.py` | 测试夹具与最小业务记录构造 |
| `apps/server/tests/test_schema_migration.py` | 迁移建表、DDL 快照一致性、降级/升级、PRAGMA、时间存储测试 |
| `apps/server/tests/test_database_constraints.py` | 关系、唯一/检查/外键/触发器/删除保护测试 |
| `apps/server/tests/test_calibration_importer_and_scripts.py` | 真实标定导入、幂等、冲突、缺少文件/相机、CLI 初始化测试 |
| `apps/server/README.md`、`apps/server/AGENTS.md`、`requirements.txt`、`pyproject.toml` | Server 模块使用说明、文件职责、依赖锁定 |
| `labs/database/demo_a_sqlite3/` | sqlite3 独立学习 Demo 与 README（含运行命令、预期/实际输出） |
| `labs/database/demo_b_sqlalchemy/` | SQLAlchemy 原生 SQL/Core/ORM 对比 Demo 与 README |
| `labs/database/demo_c_alembic/` | Alembic 建表/加字段/升级/回滚 Demo 与 README |
| `labs/database/README.md` | 学习 Demo 总览与环境说明 |
| `docs/architecture/database-design.md` | 数据库设计文档、ER 图、字段字典、CapturePacket 映射、标定与坐标约定 |
| `docs/stages/phase-02-1.md` | 本 Review Gate 1 报告 |

## 核心设计

完整设计见 `docs/architecture/database-design.md`，核心决策：

1. **SQLite 正式化**：默认数据库 `apps/server/data/crowdlens.db`，环境变量 `CROWDLENS_DATABASE_URL` 覆盖；Engine 工厂在每个连接执行 `PRAGMA foreign_keys=ON`、`journal_mode=WAL`、`busy_timeout=5000`。DDL 与 Alembic 迁移经自动测试比对字段、索引、触发器一致。
2. **表关系与约束**：
   - `scene` 1:N `camera`、`capture_session`；`camera` 1:N `camera_calibration`、`photo`；`capture_session` 1:N `capture_batch`；`capture_batch` 1:N `photo`；`photo` 1:N `detection_result`。
   - `camera_calibration`：`(camera_id, version)` 唯一；`(camera_id, calibration_id)` 唯一作为联合外键目标；部分唯一索引 `WHERE is_active = 1` 保证同一相机最多一个有效版本；触发器禁止覆盖已被 photo 引用的标定参数；外键删除统一 `RESTRICT`。
   - `capture_batch`：联合主键 `(session_id, batch_id)`，不同 Session 可复用相同 `batch_id`；`expected_camera_ids` 为 NULL 时继承 Session。
   - `photo`：联合外键 `(session_id,batch_id)`、相机外键、`(camera_id,calibration_id)` 联合外键；触发器保证 photo 相机与 Session 同场景；唯一约束 `(session_id,batch_id,camera_id)` 保证同批次同逻辑视角仅一张有效图片；`capture_id` 全局唯一；不存 `device_id`/`scene_id`/`source`/`sequence`，由会话、批次派生。
   - `detection_result`：`(capture_id,model_version,config_hash)` 唯一；CHECK 强制 `boxes` 为 JSON 数组、`inference_config` 为 JSON 对象、`person_count = json_array_length(boxes)`、耗时非负；零人结果 `boxes=[]/person_count=0` 合法，检测失败不写行。
3. **时间与坐标**：时间统一 UTC，SQLite 使用 `VARCHAR(24)` 毫秒 ISO-8601 文本（如 `2026-12-16T09:00:00.125Z`）；世界坐标右手系、地面 Z=0、单位米，`scene` 显式保存原点与范围。
4. **Session/Batch 兼容 Phase 1**：优先使用服务端初始化配置创建会话（字段可确定）；缺失时由首个合法 CapturePacket 推断创建，`started_at`/`ended_at`/`capture_interval_ms` 等无协议来源字段保持 NULL；批次首次写入序列号，后续同批次需一致。Android 不需要改动协议。
5. **WILDTRACK 标定导入**：C2→`CAM_002`/`CAL_CAM_002_V1`（CVLab2），C5→`CAM_005`/`CAL_CAM_005_V1`（IDIAP1），C6→`CAM_006`/`CAL_CAM_006_V1`（IDIAP2）；使用 `intrinsic_zero` 与 `extrinsic`，rvec 经 `cv2.Rodrigues` 转旋转矩阵，校验矩阵维度、有限性、零畸变、旋转矩阵正交与行列式；原生外参单位为 cm，与 CrowdLens 米制坐标关系为除以 100，场景原点 (-3,-9) m、范围 12m×36m；同 ID 同内容跳过，不同内容/版本占用/已有其他有效版本均拒绝覆盖。

## 学习指南

- **sqlite3 基础（Demo A）**：`sqlite3.connect()` 获取连接；`PRAGMA foreign_keys = ON` 每个连接都要执行；用 `?` 参数化传值；`commit()` 持久化、`rollback()` 撤销；`close()` 释放连接。
- **SQLAlchemy（Demo B）**：`Engine` 管理连接池；`Session` 管理事务与对象映射；原生 SQL 用 `text()`，Core 用 `Table`/`select()`/`insert()`/`update()`，ORM 用模型类与 Session；三者共用同一张 `learning_note` 表便于对比。
- **Alembic（Demo C）**：`revision`/`down_revision` 构成版本链；`upgrade`/`downgrade` 执行对应函数；SQLite 上改列使用 `batch_alter_table`；`alembic_version` 表记录当前版本。
- **标定与坐标**：相机内参 K 描述像素坐标与相机坐标关系，旋转矩阵 R/t 描述相机外参；WILDTRACK 的 `rvec` 是旋转向量，需要用 Rodrigues 转 R；平移向量单位为 cm，不能直接当作米；`intrinsic_zero` 对应已去畸变图像。

## 自动化测试结果

以下命令与结果均为 2026-12-19 实际执行：

1. `cd apps/server && .venv/bin/python -m pytest tests -q`

   ```text
   ...................                                                      [100%]
   19 passed in 1.46s
   ```

   覆盖：迁移创建七张核心表/索引/触发器；`sql/schema.sql` 与迁移字段、索引、触发器一致；降级 base 后再升级；SQLite 连接 PRAGMA；UTC 毫秒文本存储与解析；场景-相机一对多及非法场景；相机-标定一对多、重复版本、第二有效版本、非法相机、已引用标定禁止覆盖更新与删除；不同 Session 复用相同 batch_id、无效/负 sequence、删除受保护；空 expected_camera_ids 校验；photo 联合外键、缺失相机/批次/标定、跨相机标定、重复批次+视角、重复 object_key、非法 sha256、跨场景相机、删除保护；detection_result 不同模型/配置多结果、重复模型+配置、人数与 boxes 数量不一致、非法 boxes/config、零人结果、非法 capture_id、删除保护；真实 WILDTRACK 标定导入与幂等/冲突/缺少文件或相机；初始化与导入 CLI 的重复执行。

2. `.venv/bin/python -m compileall -q api database repository service storage scripts tests main.py config.py time_utils.py` → 通过（无输出）。

3. 实际数据库初始化与真实标定导入（默认 `apps/server/data/crowdlens.db`）：

   ```text
   .venv/bin/alembic upgrade head
   .venv/bin/python database/scripts/init_test_data.py
   基础数据初始化完成: 新增 scene=1 camera=3 session=1 batch=1（已存在项保持不变）
   .venv/bin/python database/scripts/import_wildtrack_calibrations.py
   标定导入完成: 新增 3，跳过已存在 0
     新增 CAL_CAM_002_V1
     新增 CAL_CAM_005_V1
     新增 CAL_CAM_006_V1
   再次执行导入：
   标定导入完成: 新增 0，跳过已存在 3
     跳过 CAL_CAM_002_V1
     跳过 CAL_CAM_005_V1
     跳过 CAL_CAM_006_V1
   ```

4. 独立学习 Demo 实际运行：
   - Demo A 输出 1–7 步，最终 `事务内数量=3，回滚后数量=2`、`数据库连接已关闭`。
   - Demo B 输出三种访问方式结果，最终 `Core delete 清理后记录数=0`、`Engine 已释放连接池`。
   - Demo C 实际验证 `0001_create_learning_note` → `0002_add_note_body` 增加 `body` 字段 → `downgrade -1` 移除 `body` 回到 `0001`，与 README 记录一致。

未执行项：Phase 2.2/2.3 相关测试、真实 Android 联调、MySQL 验收（已由 SQLite 决策替代）、Prompt 第 15 节 Demo D/E/F（已确认跳过）。无失败测试。

## 人工 Review 指南

以下命令可直接复现（在仓库根目录执行，使用已创建的 `apps/server/.venv`；如需全新环境见 `apps/server/README.md`）。

### 1. 在独立临时数据库验证迁移、初始化与真实标定导入

```bash
cd apps/server
rm -f /tmp/crowdlens_review.db /tmp/crowdlens_review.db-wal /tmp/crowdlens_review.db-shm
export CROWDLENS_DATABASE_URL="sqlite:////tmp/crowdlens_review.db"
.venv/bin/alembic upgrade head
.venv/bin/alembic current
.venv/bin/python database/scripts/init_test_data.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
```

预期：`current` 显示 `0001_initial_schema (head)`；首次初始化新增 scene=1、camera=3、session=1、batch=1；首次导入新增 3、第二次跳过 3。

### 2. 检查七张表、约束与真实标定记录

```bash
cd apps/server
.venv/bin/python - <<'EOF'
import sqlite3
connection = sqlite3.connect("/tmp/crowdlens_review.db")
connection.execute("PRAGMA foreign_keys = ON")
print("tables:", [row[0] for row in connection.execute(
    "SELECT name FROM sqlite_master WHERE type='table' "
    "AND name NOT LIKE 'sqlite_%' ORDER BY name")])
print("triggers:", [row[0] for row in connection.execute(
    "SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name")])
print("scene:", connection.execute(
    "SELECT scene_id, world_origin_x_m, world_origin_y_m, coordinate_unit, width_m, height_m "
    "FROM scene").fetchall())
print("cameras:", connection.execute(
    "SELECT camera_id, scene_id, enabled FROM camera ORDER BY camera_id").fetchall())
print("calibrations:", connection.execute(
    "SELECT calibration_id, camera_id, version, image_width, image_height, source, "
    "coordinate_unit, is_active FROM camera_calibration ORDER BY calibration_id").fetchall())
EOF
```

预期表包含 `scene, camera, camera_calibration, capture_session, capture_batch, photo, detection_result`；触发器 3 个；场景 `SCENE_ETH` 原点 `-3,-9`、单位 `m`、范围 `12×36`；三个相机和三个有效标定分别对应 `CAL_CAM_002_V1/CAM_002`、`CAL_CAM_005_V1/CAM_005`、`CAL_CAM_006_V1/CAM_006`，单位 `cm`、`is_active=1`。

### 3. 运行自动测试

```bash
cd apps/server
.venv/bin/python -m pytest tests -q
```

预期：`19 passed`。

### 4. 查看设计与实现文件

- 数据库设计、ER 图、完整字段字典、CapturePacket V1 映射：`docs/architecture/database-design.md`
- SQLite DDL：`apps/server/database/sql/schema.sql`
- ORM 模型：`apps/server/database/models/`
- Alembic 迁移：`apps/server/database/migrations/versions/0001_initial_schema.py`
- 标定导入与初始化脚本：`apps/server/scripts/`
- 学习 Demo：`labs/database/README.md` 及各子目录 README

### 5. 运行学习 Demo

```bash
python3 labs/database/demo_a_sqlite3/demo_sqlite3.py
apps/server/.venv/bin/python labs/database/demo_b_sqlalchemy/demo_sqlalchemy.py
cd labs/database/demo_c_alembic
rm -f /tmp/crowdlens_lab_alembic.db
../../../apps/server/.venv/bin/alembic upgrade head
../../../apps/server/.venv/bin/alembic downgrade -1
../../../apps/server/.venv/bin/alembic upgrade head
```

预期输出与各 Demo README 的“实际验证结果”一致。

### Review Gate 1 检查项对应证据

| 检查项 | 证据 |
| --- | --- |
| 1. 七张核心表成功创建 | `test_migration_creates_core_tables_and_indexes`、`alembic upgrade head` 后表查询 |
| 2. 场景与相机一对多 | `test_scene_camera_one_to_many_and_foreign_key` |
| 3. 相机与标定版本一对多 | `test_camera_calibration_versions_and_single_active` |
| 4. 不同 Session 可用相同 batch_id | `test_sessions_can_reuse_batch_id_and_batch_constraints` |
| 5. 非法场景/相机/批次/标定关联受约束 | `test_database_constraints.py` 各外键/触发器/CHECK 用例 |
| 6. 同批次同视角重复图片受约束 | `test_photo_relationship_and_uniqueness_constraints` |
| 7. 一张图片多份不同模型/配置结果 | `test_detection_result_constraints_and_multiple_configs` |
| 8. 相同模型和配置重复结果受约束 | `test_detection_result_constraints_and_multiple_configs` |
| 9. 标定真实导入且可查来源版本 | `test_imports_real_wildtrack_calibrations_and_is_idempotent`、实际导入输出与查询 |
| 10. 迁移可在独立测试环境复现 | `test_migration_can_downgrade_and_upgrade`、`test_ddl_snapshot_matches_migration`、CLI 子进程测试 |

## 风险与限制

- SQLite 为单写者模型，当前 WAL + busy_timeout 只缓解锁冲突；尚未进行多进程并发写入压测，Phase 2.3/3 引入 Worker 时需控制事务长度并复测。
- WILDTRACK 官方归档缺少 Zip64 记录，标准 `unzip` 对超过 4GB 偏移条目会报偏移警告；本机已修正偏移提取 `datasets/wildtrack/Wildtrack_dataset/calibrations/`（数据集目录被 Git 忽略）。其他环境需要从同一归档提取真实标定目录，否则导入脚本会明确失败（不使用伪造矩阵）；完整图像/标注解压步骤尚未提供一键脚本。
- 世界坐标 cm→m 转换依据 WILDTRACK README 标注网格公式，并用少量标注脚点反投影做了坐标一致性抽查；完整像素到地面投影与 H 矩阵验证按 Prompt 留到 Phase 3。
- 触发器（同场景校验、已引用标定禁止覆盖）依赖 SQLite 语法；若将来迁移到其他数据库需要重写。
- `init_test_data.py` 中 `alarm_threshold=30` 为演示/测试示例值，不是最终业务配置。
- Phase 2.2 Detection Engine、Phase 2.3 上传/存储/联调均未实施；Prompt 第 15 节独立学习 Demo 已按确认跳过。

## 下一阶段建议

下一阶段为 **Phase 2.2 Detection Engine**（需项目负责人明确审核通过本报告后启动）：按 `apps/server/Prompt.md` 实现独立 `packages/detection-engine/` 算法包、YOLOv8n 基线、CPU 推理与内存控制、WILDTRACK C2/C5/C6 检测实验与精度/性能记录，并完成 Review Gate 2；在此之前不得启动 Phase 2.3。

## Review 状态

**APPROVED**（项目负责人 2026-12-21 确认 Review 通过；Phase 2.2 已先按合并 Review 要求实现，Phase 2.3 已随后启动）
