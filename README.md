# CrowdLens

CrowdLens 是面向多视角人群监测的分阶段项目。当前交付范围是阶段一：PC 侧 CrowdLens Simulator 与 Android CrowdLens Edge，通过局域网验证同步帧获取、相机采集、HTTP multipart 图像上传以及 MQTT 状态与批次命令通知。

## 阶段一模块

- [Simulator 操作与数据导入](apps/simulator/README.md)：FastAPI 服务、动态视角条目控制台、WILDTRACK 导入、HTTP 测试接收端与 MQTT 状态/命令通道。
- [Edge Android 工程与联调](apps/edge/README.md)：Jetpack Compose MVVM、CameraX、HTTP multipart 和 MQTT 客户端。
- [阶段一记录](docs/stages/phase-01.md)：实现范围、命令、验证状态、已知限制和下一阶段接口。
- CapturePacket V1 契约：[JSON Schema](packages/contracts/capture.schema.json) 与[示例](packages/contracts/capture.example.json)。

## 快速启动

Simulator 需要 Python 3.11 或更高版本。首次安装依赖（从仓库根目录执行）：

```bash
python3 -m venv apps/simulator/.venv
apps/simulator/.venv/bin/pip install -r apps/simulator/requirements.txt
```

### 阶段一后端启动命令组（Simulator + MQTT Broker）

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
- Simulator 启动后会在终端打印 Edge 手机端需要填写的配置参数：Simulator URL、上传接收 URL、MQTT Broker URL、会话/场景以及各模拟客户端的 `deviceId` / `cameraId` 映射。
- 控制台地址为 `http://localhost:8000`，接口文档为 `http://localhost:8000/docs`。

### Android 构建

Android 工程使用 Android Studio 打开 `apps/edge/`，或在安装 JDK 17+ 与 Android SDK Platform 37 后运行 Gradle Wrapper（插件和依赖优先使用腾讯云镜像）：

```bash
cd apps/edge
./gradlew :app:assembleDebug
```

Debug APK 输出到 `apps/edge/app/build/outputs/apk/debug/app-debug.apk`。

完整设备、局域网、防火墙与 MQTT 步骤见两个模块 README。WILDTRACK 使用官方 EPFL 下载源；归档和解压后的图像保存在 `datasets/`，不会提交 Git。

## 目录

```text
apps/simulator/       PC 管理与测试接收端
apps/edge/            Android 采集与传输应用
packages/contracts/   共享 CapturePacket V1 契约
datasets/             本地数据集，不纳入版本控制
infra/mosquitto/      阶段一可选 MQTT Broker
docs/stages/          阶段交付与实测记录
```

本阶段不包含正式 Server、数据库、MinIO、检测算法或融合看板。阶段范围遵循根目录 `AGENTS.md`。
