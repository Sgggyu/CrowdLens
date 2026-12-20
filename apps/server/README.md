# CrowdLens Server

## 这是什么

CrowdLens 是一个「多视角人群监测系统」：手机拍到不同角度的画面后上传图片，后台识别照片里的人、估算人数与密度，最后在网页上展示。

**Server 是整个系统的后台**，扮演两个角色：

- 接收 Android App 上传的图片和元数据（上传接口）；
- 把这些数据存起来、查询出来，供后续检测、融合分析和网页看板使用。

**当前进度**：已完成数据库设计部分（Phase 2.1）——七张核心表、SQLite 迁移脚本、真实 WILDTRACK 标定导入和测试。检测引擎已独立放在 `packages/detection-engine/`（Phase 2.2）；正式的图片上传接口、对象存储（MinIO）和查询接口属于 Phase 2.3，**尚未实现**，所以现在还没有可启动的 Web 服务，下面的命令用于初始化数据库和验证。

> 设计细节见 [docs/architecture/database-design.md](../../docs/architecture/database-design.md)，阶段与 Review 状态见 [docs/stages/phase-02-1.md](../../docs/stages/phase-02-1.md)、[REVIEW.md](../../REVIEW.md)。

## 快速开始

要求 Python 3.11+，在仓库根目录执行：

```bash
python3 -m venv apps/server/.venv
apps/server/.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  -r apps/server/requirements.txt
```

> 若 `python3 -m venv` 提示缺少 `ensurepip`，先安装 `python3.12-venv`，或用已有虚拟环境的 pip：`<已有venv>/bin/pip --python apps/server/.venv/bin/python install ...`。

初始化数据库（在 `apps/server` 目录执行，脚本幂等可重复运行）：

```bash
cd apps/server
.venv/bin/alembic upgrade head                       # 1. 建表
.venv/bin/python scripts/init_test_data.py           # 2. 场景、相机、会话与示例批次
.venv/bin/python scripts/import_wildtrack_calibrations.py  # 3. 导入 WILDTRACK 真实标定
```

标定导入默认读取 `datasets/wildtrack/Wildtrack_dataset/calibrations`，可用 `--calibration-dir` 指定其他目录；目录不存在或缺少文件会直接报错，不会用伪造数据替代。

## 配置

- 数据库是 SQLite 文件，默认在 `apps/server/data/crowdlens.db`（本地运行数据，不提交 Git），不需要 Docker 或 MySQL。
- 可用环境变量切换位置：`export CROWDLENS_DATABASE_URL="sqlite:////tmp/crowdlens_dev.db"`
- 连接会自动开启外键约束、WAL 和 busy_timeout，由 `crowdlens_server.database.base.create_database_engine` 统一创建。

## 数据表（当前已建 7 张）

| 表 | 存什么 |
| --- | --- |
| `scene` | 场景名称、尺寸（米）、人数告警阈值 |
| `camera` | 逻辑视角（不绑定具体手机） |
| `camera_calibration` | 每个视角的标定参数及版本 |
| `capture_session` | 一次采集会话 |
| `capture_batch` | 同步批次 |
| `photo` | 上传图片的元数据与存储对象 key |
| `detection_result` | 单图检测框与人数结果 |

融合结果、密度网格、告警等表留到后续阶段。完整字段字典、ER 图和元数据映射见数据库设计文档。

## 测试

```bash
cd apps/server
.venv/bin/python -m pytest tests -q
```

## 技术栈

Python 3.11+、FastAPI（后续阶段）、SQLAlchemy 2、Alembic、SQLite 3、NumPy、OpenCV。
