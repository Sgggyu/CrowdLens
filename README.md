# CrowdLens

CrowdLens 是面向多视角人群监测的分阶段项目。当前交付范围是阶段一：PC 侧 CrowdLens Simulator 与 Android CrowdLens Edge，通过局域网验证同步帧获取、相机采集、HTTP multipart 和 MQTT 小图通信。

## 阶段一模块

- [Simulator 操作与数据导入](apps/simulator/README.md)：FastAPI 服务、三视角控制台、WILDTRACK 导入、HTTP 测试接收端与 MQTT 测试。
- [Edge Android 工程与联调](apps/edge/README.md)：Jetpack Compose MVVM、CameraX、HTTP multipart 和 MQTT 客户端。
- [阶段一记录](docs/stages/phase-01.md)：实现范围、命令、验证状态、已知限制和下一阶段接口。
- CapturePacket V1 契约：[JSON Schema](packages/contracts/capture.schema.json) 与[示例](packages/contracts/capture.example.json)。

## 快速启动

Simulator 需要 Python 3.11 或更高版本。首次安装并启动：

```bash
python3 -m venv apps/simulator/.venv
apps/simulator/.venv/bin/pip install -r apps/simulator/requirements.txt
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

在浏览器打开 `http://localhost:8000`。Android 工程使用 Android Studio 打开 `apps/edge/`，或在安装 JDK 17+ 与 Android SDK Platform 37 后运行 Gradle Wrapper（插件和依赖优先使用腾讯云镜像）：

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
