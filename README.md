# CrowdLens

CrowdLens 是面向多视角人群监测的分阶段项目。阶段一已完成 PC 侧 CrowdLens Simulator 与 Android CrowdLens Edge 的局域网同步帧获取、相机采集、HTTP multipart 图像上传以及 MQTT 状态与批次命令通知。阶段二已实现 **Phase 2.1 Database Design**（正式数据库为 SQLite 3）与 **Phase 2.2 Detection Engine**，两者等待项目负责人 Review；详细 Review 入口见根目录 **[REVIEW.md](REVIEW.md)**。Phase 2.3 Storage & Integration 尚未启动。

## 阶段一模块

- [Simulator 操作与数据导入](apps/simulator/README.md)：FastAPI 服务、动态视角条目控制台、WILDTRACK 导入、HTTP 测试接收端与 MQTT 状态/命令通道。
- [Edge Android 工程与联调](apps/edge/README.md)：Jetpack Compose MVVM、CameraX、HTTP multipart 和 MQTT 客户端。
- [阶段一记录](docs/stages/phase-01.md)：实现范围、命令、验证状态、已知限制和下一阶段接口。
- CapturePacket V1 契约：[JSON Schema](packages/contracts/capture.schema.json) 与[示例](packages/contracts/capture.example.json)。

## 阶段二模块（Review 中）

- **[REVIEW.md](REVIEW.md)**：Review Gate 1（数据库）与 Gate 2（检测引擎）统一入口、状态、关键指标与快速复核命令。
- [Server 模块说明](apps/server/README.md)：SQLAlchemy ORM、Alembic 迁移、WILDTRACK 标定导入、测试数据脚本与测试命令。
- [数据库设计文档](docs/architecture/database-design.md)：ER 图、完整字段字典、CapturePacket V1 字段映射、约束与坐标约定。
- [Phase 2.1 Review Gate 1 报告](docs/stages/phase-02-1.md)：交付物、设计、测试结果、人工验证指南与风险限制。
- [Detection Engine 模块说明](packages/detection-engine/README.md)：YOLOv8n 独立检测包、依赖权重、接口、DB 映射与示例命令。
- [Phase 2.2 Review Gate 2 报告](docs/stages/phase-02-2.md)：检测引擎设计、WILDTRACK 精度/性能/内存实验、测试与复核指南。
- [WILDTRACK 检测实验](packages/detection-engine/experiments/wildtrack/README.md)：30 张 C2/C5/C6 样本实验记录与结果 JSON。
- 检测框可视化本地示例：`datasets/wildtrack_experiments/visualizations/`（本地生成，不提交 Git）。
- [数据库独立学习 Demo](labs/database/README.md)：sqlite3、SQLAlchemy、Alembic 三个独立实验（Prompt 第 15 节 MinIO/FastAPI/Redis Demo 已确认跳过）。

## 快速启动

### 阶段一：Simulator + MQTT Broker

Simulator 需要 Python 3.11 或更高版本。首次安装依赖（从仓库根目录执行）：

```bash
python3 -m venv apps/simulator/.venv
apps/simulator/.venv/bin/pip install -r apps/simulator/requirements.txt
```

阶段一后端由 MQTT Broker 与 Simulator 组成。本机已安装 `mosquitto` 时，可用下面这个命令组一起启动（前台运行；`Ctrl+C` 结束 Simulator 时会一并停止 Broker）：

```bash
mosquitto -c infra/mosquitto/mosquitto.conf -v &
MOSQUITTO_PID=$!
trap 'kill "$MOSQUITTO_PID" 2>/dev/null' EXIT
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

也可以拆成两个终端分别启动：

```bash
# 终端 1：MQTT Broker（已安装 mosquitto 时）
mosquitto -c infra/mosquitto/mosquitto.conf -v

# 或用 Docker Compose 启动 Broker
docker compose -f infra/mosquitto/compose.yaml up -d

# 终端 2：Simulator
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

- Ubuntu 如未安装 mosquitto：`sudo apt install -y mosquitto`；若系统服务占用了 1883 端口，先执行 `sudo systemctl stop mosquitto`。
- Simulator 启动后会打印 Edge 手机端配置参数（URL、MQTT、会话/场景与设备/摄像头映射）；控制台 `http://localhost:8000`，接口文档 `http://localhost:8000/docs`。

### 阶段二 Phase 2.1：SQLite 数据库初始化与标定导入

阶段二使用 SQLite 3，无需 Docker/MySQL。首次安装依赖（从仓库根目录执行）：

```bash
python3 -m venv apps/server/.venv
apps/server/.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  -r apps/server/requirements.txt
```

执行迁移、初始化基础数据与导入真实 WILDTRACK C2/C5/C6 标定（在 `apps/server` 目录）：

```bash
cd apps/server
.venv/bin/alembic upgrade head
.venv/bin/python scripts/init_test_data.py
.venv/bin/python scripts/import_wildtrack_calibrations.py
.venv/bin/python -m pytest tests -q
```

默认数据库文件为 `apps/server/data/crowdlens.db`（不提交 Git）；可用 `CROWDLENS_DATABASE_URL` 指定其他 SQLite 路径。标定文件来自本地已提取的 `datasets/wildtrack/Wildtrack_dataset/calibrations/`，缺失时导入脚本会明确失败。详细命令与人工 Review 指南见 [Phase 2.1 报告](docs/stages/phase-02-1.md)。

### 阶段二 Phase 2.2：Detection Engine

独立检测包位于 `packages/detection-engine/`，不依赖后端数据库或 API。首次准备环境（CPU 版 PyTorch 与依赖）：

```bash
cd packages/detection-engine
.venv/bin/python -m pytest tests -q
.venv/bin/python examples/detect_single.py \
  ../../datasets/wildtrack/Wildtrack_dataset/Image_subsets/C2/00000325.png \
  --capture-id 550e8400-e29b-41d4-a716-446655440000 --camera-id CAM_002
.venv/bin/python experiments/wildtrack/run_wildtrack_experiment.py
```

权重 `weights/yolov8n.pt` 与实验图片在本地被忽略目录；获取方式与 SHA-256 见 [Detection Engine README](packages/detection-engine/README.md)。详细实验与复核命令见 [Phase 2.2 报告](docs/stages/phase-02-2.md)。

### Android 构建

Android 工程使用 Android Studio 打开 `apps/edge/`，或在安装 JDK 17+ 与 Android SDK Platform 37 后运行 Gradle Wrapper（插件和依赖优先使用腾讯云镜像）：

```bash
cd apps/edge
./gradlew :app:assembleDebug
```

Debug APK 输出到 `apps/edge/app/build/outputs/apk/debug/app-debug.apk`。完整设备、局域网、防火墙与 MQTT 步骤见两个模块 README。WILDTRACK 使用官方 EPFL 下载源；归档和解压后的图像保存在 `datasets/`，不会提交 Git。

## 目录

```text
apps/simulator/       PC 管理与测试接收端
apps/edge/            Android 采集与传输应用
apps/server/          Phase 2.1 数据库模型、迁移、标定导入脚本（后续正式 Server）
packages/detection-engine/  Phase 2.2 独立 YOLOv8n 人员检测算法包、Demo 与实验
packages/contracts/   共享 CapturePacket V1 契约
datasets/             本地数据集与本地实验输出，不纳入版本控制
labs/database/        独立数据库学习 Demo
infra/mosquitto/      阶段一可选 MQTT Broker
docs/architecture/    数据库设计等架构文档
docs/stages/          阶段交付与实测记录
REVIEW.md             Review Gate 1 + Gate 2 汇总入口
```

当前阶段范围遵循根目录 `AGENTS.md` 与 `apps/server/Prompt.md`；Phase 2.1 与 Phase 2.2 已完成交付并停止开发，等待项目负责人人工 Review Gate 审核，Phase 2.3 尚未启动。
