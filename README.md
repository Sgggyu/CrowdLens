# CrowdLens

CrowdLens 是一个面向多视角人群监测的分阶段项目：几台手机从不同角度拍摄同一场地，把图片上传到 PC 后端，后端识别人群、估算人数与密度，最后在网页上展示。

当前进度：

- **阶段一 数据感知层**：PC 模拟端 Simulator + Android 采集 App Edge，已完成局域网联调。
- **阶段二 Phase 2.1 / 2.2**：SQLite 数据库设计与独立 YOLOv8n 检测引擎，已通过 Review。
- **阶段二 Phase 2.3**：Server 正式 API、MinIO 原图存储、单图检测接入与 Vue Studio Demo 已实现，等待 Review Gate 3。
- Phase 3（多视角融合）尚未开始。

## 快速启动

### 阶段二 Server + MinIO + Studio（Phase 2.3）

首次安装 Server 依赖并初始化数据库（在仓库根目录执行）：

```bash
python3 -m venv apps/server/.venv
apps/server/.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  -r apps/server/requirements.txt
apps/server/.venv/bin/pip install --no-deps -e packages/detection-engine

cd apps/server
.venv/bin/alembic upgrade head
.venv/bin/python database/scripts/init_test_data.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
cd ../..
```

启动 MinIO + Server（本机无 Docker 时使用本地 MinIO 二进制，首次下载说明见 [infra/minio/README.md](infra/minio/README.md)）：

```bash
# 终端 1：MinIO
infra/minio/start-local.sh

# 终端 2：Server（默认端口 8001）
apps/server/.venv/bin/uvicorn main:app --app-dir apps/server --host 0.0.0.0 --port 8001
```

或一个命令组同时启动（`Ctrl+C` 一并停止）：

```bash
infra/minio/start-local.sh > infra/minio/minio.log 2>&1 &
MINIO_PID=$!
trap 'kill "$MINIO_PID" 2>/dev/null' EXIT
apps/server/.venv/bin/uvicorn main:app --app-dir apps/server --host 0.0.0.0 --port 8001
```

启动后访问：

- 接口文档：<http://localhost:8001/docs>
- 业务接口说明：[docs/api/server-api.md](docs/api/server-api.md)
- Vue Studio Demo（检测框与数据写入日志）：先构建界面再访问 <http://localhost:8001/studio/>

```bash
cd apps/studio
npm install --cache .npm-cache --registry=https://registry.npmmirror.com
npm run build
```

手机 Edge 切换到正式 Server 时，只需把上传地址从阶段一的 `http://<PC-IP>:8000/api/v1/test/uploads` 改为 `http://<PC-IP>:8001/api/v1/captures`。

### 阶段一 Simulator + MQTT Broker

Simulator 需要 Python 3.11+，首次安装依赖：

```bash
python3 -m venv apps/simulator/.venv
apps/simulator/.venv/bin/pip install -r apps/simulator/requirements.txt
```

本机已安装 `mosquitto` 时，可用命令组启动（`Ctrl+C` 一并停止 Broker）：

```bash
mosquitto -c infra/mosquitto/mosquitto.conf -v &
MOSQUITTO_PID=$!
trap 'kill "$MOSQUITTO_PID" 2>/dev/null' EXIT
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

也可以拆成两个终端（Broker 可用 `docker compose -f infra/mosquitto/compose.yaml up -d`）：

```bash
mosquitto -c infra/mosquitto/mosquitto.conf -v
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

- Ubuntu 未安装 mosquitto：`sudo apt install -y mosquitto`；若系统服务占用 1883 端口，先 `sudo systemctl stop mosquitto`。
- Simulator 启动后终端会打印 Edge 手机端配置参数；控制台 <http://localhost:8000>，接口文档 <http://localhost:8000/docs>。

### Android Edge 构建

使用 Android Studio 打开 `apps/edge/`，或在安装 JDK 17+、Android SDK Platform 37 后执行：

```bash
cd apps/edge
./gradlew :app:assembleDebug
```

APK 输出：`apps/edge/app/build/outputs/apk/debug/app-debug.apk`。设备、局域网、防火墙步骤见 [Edge README](apps/edge/README.md)。

## 模块与文档

- [Simulator](apps/simulator/README.md)：PC 模拟数据发送平台、WILDTRACK 导入、测试接收端与 MQTT 通道。
- [Edge](apps/edge/README.md)：Android 采集端（模拟模式 / 相机模式）。
- [Server](apps/server/README.md) 与 [业务接口文档](docs/api/server-api.md)：FastAPI 接口、MinIO、SQLite、单图检测。
- [Studio Demo](apps/studio/README.md)：Vue 检测框与数据写入演示页面。
- [Detection Engine](packages/detection-engine/README.md)：独立 YOLOv8n 检测包与 WILDTRACK 实验。
- [CapturePacket V1 契约](packages/contracts/capture.schema.json)：上传元数据 JSON Schema。
- [MinIO 运行说明](infra/minio/README.md)：Docker Compose 与本地二进制启动。
- **[REVIEW.md](REVIEW.md)**：各阶段 Review Gate 状态与复核命令汇总。
- 阶段记录：[阶段一](docs/stages/phase-01.md)、[Phase 2.1](docs/stages/phase-02-1.md)、[Phase 2.2](docs/stages/phase-02-2.md)、[Phase 2.3](docs/stages/phase-02-3.md)。
- 架构与设计：[数据库设计](docs/architecture/database-design.md)、[AGENTS.md](AGENTS.md)。

## 目录

```text
apps/simulator/             PC 模拟数据发送与测试接收端
apps/edge/                  Android 采集与传输应用
apps/server/                FastAPI Server：API、MinIO、SQLite、检测接入
apps/studio/                Vue Studio Demo（检测框与数据写入日志）
packages/detection-engine/  独立 YOLOv8n 人员检测包
packages/contracts/         共享 CapturePacket V1 契约
datasets/                   本地数据集与实验输出（不提交 Git）
infra/minio/                MinIO 配置与本地启动脚本
infra/mosquitto/            阶段一可选 MQTT Broker
docs/api/                   业务接口文档
docs/architecture/          数据库设计等架构文档
docs/stages/                阶段交付与实测记录
REVIEW.md                   各阶段 Review Gate 汇总入口
```

当前阶段范围遵循根目录 `AGENTS.md` 与 `apps/server/Prompt.md`：Phase 2.3 已交付并停止开发，等待项目负责人人工 Review Gate 3 审核，未获批准不启动 Phase 3。
