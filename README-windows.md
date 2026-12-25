# CrowdLens（Windows 版）

本文是根目录 [README.md](README.md) 的 Windows（PowerShell）版本，面向 Windows 10/11；项目功能与 Linux/macOS 版本一致，操作命令换成 PowerShell 等价写法。

CrowdLens 用于从多个角度观察同一场地的人群。手机或 PC 模拟端上传同步批次的现场照片后，系统自动完成单图行人检测、多视角地面投影与去重融合、俯视密度热力图、区域统计和超员告警，并在网页端集中查看监控画面、热力图、历史趋势与告警记录。

当前能力与限制：

- 已支持阶段一（数据感知与传输）、阶段二（SQLite/MinIO 持久化与单图检测）、阶段三（独立融合引擎、融合结果、告警、MQTT/SSE 通知）与阶段四（Vue 3 Studio 六个页面）；
- 模拟模式使用 WILDTRACK c2/c5/c6 真实标定，可完成三视角融合；
- 手机相机模式当前上传 `calibration_id=null`，只能做单图检测；真实手机多视角融合需要先为手机相机导入标定；
- 服务面向局域网演示，无登录鉴权、CORS 开放、MQTT 匿名；不要暴露到公网或用于真实人像公网传输。

Windows 与 Linux/macOS 的主要差异：

- 虚拟环境可执行文件位于 `.venv\Scripts\`（Linux/macOS 为 `.venv/bin/`）；
- 命令在 PowerShell 中执行，下载权重使用 `curl.exe`（避免 PowerShell 的 `curl` 别名）；若系统没有 `py` 启动器，可将命令中的 `py -3` 替换为 `python`；
- 本地 MinIO 二进制与 `start-local.sh` 仅提供 Linux 版本，Windows 需安装并启动 Docker Desktop，用 Docker Compose 运行 MinIO 与 MQTT Broker；
- Android 构建使用 `gradlew.bat`，查看局域网地址使用 `ipconfig`。

## 首次准备（只做一次）

### 1. 克隆仓库

首次获取项目时执行，已有本地仓库可跳过本步直接进入下一步。

```powershell
# 克隆 CrowdLens 仓库并进入项目根目录
git clone https://github.com/Sgggyu/CrowdLens.git
cd CrowdLens
```

以下命令都在仓库根目录的 PowerShell 中执行，要求 Python 3.11+、Node.js 20+（仅构建网页端需要）与网络连接；首次启动服务前需安装并启动 Docker Desktop（用于 MinIO 与可选 MQTT Broker）。已有虚拟环境时可跳过对应步骤。

### 2. 安装后端依赖

```powershell
# 创建 Server 虚拟环境并安装接口、MinIO、MQTT、融合算法与检测所需依赖
py -3 -m venv apps\server\.venv
apps\server\.venv\Scripts\pip.exe install -i https://pypi.tuna.tsinghua.edu.cn/simple -r apps\server\requirements.txt
apps\server\.venv\Scripts\pip.exe install --no-deps -e packages\detection-engine
```

`apps\server\requirements.txt` 已包含 `-e ../../packages/fusion-engine`，会同时以可编辑方式安装融合算法包。如果只安装独立融合包，可执行：

```powershell
# 单独安装融合算法包（含测试依赖）
apps\server\.venv\Scripts\pip.exe install -i https://pypi.tuna.tsinghua.edu.cn/simple -e "packages\fusion-engine[test]"
```

### 3. 安装 Simulator 依赖

```powershell
# 创建 Simulator 虚拟环境并安装模拟数据平台运行所需依赖
py -3 -m venv apps\simulator\.venv
apps\simulator\.venv\Scripts\pip.exe install -i https://pypi.tuna.tsinghua.edu.cn/simple -r apps\simulator\requirements.txt
```

### 4. 准备检测权重

检测需要 `packages/detection-engine/weights/yolov8n.pt`，该文件不随仓库提交。

```powershell
# 检查本地是否已有检测权重文件（返回 True 即可跳过下一步）
Test-Path packages\detection-engine\weights\yolov8n.pt
```

返回 `False` 时执行：

```powershell
# 从镜像下载 YOLOv8n 权重到检测包默认位置
New-Item -ItemType Directory -Force packages\detection-engine\weights | Out-Null
curl.exe -L --fail -o packages\detection-engine\weights\yolov8n.pt https://hf-mirror.com/Ultralytics/YOLOv8/resolve/main/yolov8n.pt
```

### 5. 准备 WILDTRACK 图片

模拟模式使用 WILDTRACK 的 C2、C5、C6 三个视角。官方完整归档约 6.8 GB，下载前请阅读 [EPFL 数据集页面](https://www.epfl.ch/labs/cvlab/data/data-wildtrack/) 与数据随附条款，确认课程使用与分发限制。已有 `datasets\Wildtrack_dataset_full.zip` 时可跳过下载，直接执行提取命令。

```powershell
# 按 32 MiB 分片并行断点下载官方归档到 datasets（约 6.8 GB，支持中断后重跑续传）
py -3 scripts\download_wildtrack_parallel.py --workers 48

# 从归档稳健提取 C2、C5、C6 每个视角全部 401 帧与标注到 datasets/wildtrack（约 3.2 GB）
py -3 packages\detection-engine\experiments\wildtrack\prepare_wildtrack_samples.py --all-frames
```

成功标志：`datasets\wildtrack\Wildtrack_dataset\Image_subsets\{C2,C5,C6}` 下各有 401 张 PNG，`annotations_positions` 下有 400 个 JSON。该归档缺少 Zip64 记录，标准解压工具可能失败，因此下载后使用上面的提取脚本。数据集图片不随仓库分发，均保存在本地忽略目录 `datasets\`。

### 6. 准备 MinIO 与 MQTT Broker

Windows 使用 Docker Desktop 运行 MinIO 与 MQTT Broker（可选），无需下载本地二进制。启动与检查方式：

```powershell
# 确认 Docker Desktop 已启动且 compose 可用
docker compose version
```

MQTT Broker 为可选组件，不启动时 Server 只记录告警，不影响融合与查询。

### 7. 初始化数据库

初始化脚本可以重复执行，已存在的数据会保留。已有数据库升级时同样执行 `alembic upgrade head` 应用 Phase 3 迁移。

```powershell
# 建表并导入示例场景、WILDTRACK 三视角会话和真实标定
Set-Location apps\server
.venv\Scripts\alembic.exe upgrade head
.venv\Scripts\python.exe database\scripts\init_test_data.py
.venv\Scripts\python.exe database\scripts\import_wildtrack_calibrations.py
Set-Location ..\..
```

### 8. 构建网页端

```powershell
# 安装前端依赖并生成 Server 可直接托管的静态页面
Set-Location apps\studio
npm install --cache .npm-cache --registry=https://registry.npmmirror.com
npm run build
Set-Location ..\..
```

## 启动服务并查看结果

下面各 PowerShell 终端都从仓库根目录开始，并保持运行（模拟模式需启动 Simulator，MQTT Broker 可选）。Windows 防火墙首次可能弹窗，请允许专用网络访问 8000 与 8001 端口，否则手机无法从局域网连接。

### 终端 1：启动 Simulator（使用模拟模式时）

模拟模式需要用 Simulator 下发 WILDTRACK 图片与批次元数据。请先完成「首次准备」中的 Simulator 依赖与 WILDTRACK 图片准备。

```powershell
# 在 8000 端口启动模拟数据平台，供手机拉取同步帧
apps\simulator\.venv\Scripts\uvicorn.exe simulator.main:app --app-dir apps\simulator --host 0.0.0.0 --port 8000
```

看到 `Uvicorn running on http://0.0.0.0:8000` 后，在浏览器打开控制台 <http://localhost:8000>，在「数据集」页填写目录 `datasets/wildtrack` 和每个视角导入张数（0 或留空表示导入全部 401 张），点击「导入三视角」；再在「运行总览」手动推进或开启「自动发布帧」。手机端 Simulator 地址填 `http://<PC局域网IP>:8000`，不能填 `localhost`。详细说明见 [Simulator README](apps/simulator/README.md)。

### 终端 2：启动 MinIO 图片存储

```powershell
# 在第二个 PowerShell 终端中启动 MinIO 容器，监听 9000/9001 端口并保存上传原图
docker compose -f infra\minio\compose.yaml up
```

看到容器输出监听地址并保持该终端运行后，打开终端 3。MinIO 默认账号 `crowdlens`、密码 `crowdlens123456`，仅用于局域网实验。详细说明见 [MinIO 运行说明](infra/minio/README.md)。

### 终端 3：启动 MQTT Broker（可选）

```powershell
# 在第三个 PowerShell 终端中启动 Mosquitto 容器，监听 1883 端口用于融合与告警结果通知
docker compose -f infra\mosquitto\compose.yaml up
```

看到容器启动并保持该终端运行即可。不启动时 Server 仍能正常工作，只是不会发出 MQTT 通知。

### 终端 4：启动 CrowdLens 后端

```powershell
# 在第四个 PowerShell 终端中于 8001 端口启动接口服务、融合任务与网页端
apps\server\.venv\Scripts\uvicorn.exe main:app --app-dir apps\server --host 0.0.0.0 --port 8001
```

看到 `Application startup complete` 和 `Uvicorn running on http://0.0.0.0:8001` 表示启动成功。随后在浏览器确认：

- 接口文档：<http://localhost:8001/docs>，能看到场景、相机、融合、告警等接口即后端正常；
- 网页端：<http://localhost:8001/studio/>，左侧显示六个页面、右上角显示实时连接状态即正常；
- 健康检查：`curl.exe http://localhost:8001/api/v1/health` 返回 `{"status":"ok","database":"ok","storage_bucket":"crowdlens-raw",...}`。

如果页面无法打开，先查看终端 4 的启动报错；如果健康状态显示 MinIO 不可用，先确认终端 2 的 MinIO 容器已启动并监听 9000 端口。

## 上传图片并查看融合结果

网页端只有在收到上传图片后才会显示检测与融合数据。可以使用安卓手机或 PC 模拟端上传。

**使用安卓手机**时，先按 [Edge README](apps/edge/README.md) 安装并打开 App，再在 PC 的 PowerShell 中查看局域网 IPv4 地址：

```powershell
# 查看 PC 当前局域网 IPv4 地址，在输出中找到并替换下面的 <PC局域网IP>
ipconfig
```

在 App「配置」页填写 Simulator 地址 `http://<PC局域网IP>:8000`，上传接收地址 `http://<PC局域网IP>:8001/api/v1/captures`。模拟模式使用初始化脚本已创建的 `EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`，并需要先按「终端 1」启动 Simulator；相机模式或自定义 `camera_id` 需要先通过接口注册对应相机（见 [业务接口文档](docs/api/server-api.md)）。

**使用 PC 模拟端或快速生成 30 张样例**时，在保持终端 1 Simulator、终端 2 MinIO 与终端 4 Server 运行的前提下执行（会向 Server 上传 10 个 WILDTRACK 同步批次共 30 张图）：

```powershell
# 从 Simulator 拉取 30 张 WILDTRACK 样例并上传，批次完整后自动触发融合
apps\server\.venv\Scripts\python.exe apps\server\scripts\verify_phase23_simulator.py
```

执行完成后在浏览器打开 <http://localhost:8001/studio/>，页面功能如下：

1. 「总览」查看最新融合人数、最近批次趋势、告警摘要与最新图片；
2. 「多视角监控」查看三视角原图、检测框、单图人数，以及三视角卡片下方的俯视密度热力图，页面自动跟随最新完整批次；
3. 「场景与标定」编辑场景尺寸、阈值、网格分辨率、区域与相机安装姿态，创建或激活标定（支持四点求解单应矩阵）；
4. 「历史分析」查看融合人数与各相机人数趋势；
5. 「告警管理」调整场景阈值、查看并确认告警；
6. 「设备管理」查看逻辑相机与其标定版本（系统不管理物理设备）。

如果上传返回 `409`，说明同一会话、同一批次、同一视角已经存在一张图片（模拟发布循环到已上传批次时会重复触发）。可先在 Studio 顶部点击「清理批次」清理当前会话的全部批次及关联检测、融合、告警与原图，再让手机重新导入；也可调用 `DELETE /api/v1/sessions/{session_id}/batches`。排查说明见 [Server README](apps/server/README.md)。

## 验证融合结果（WILDTRACK 10 个批次）

保持 MinIO、Server 运行，并且数据库中已有 WILDTRACK 30 张图片及检测结果时，可以触发全部完整批次融合并与标注对比：

```powershell
# 触发融合、核对密度积分并与 WILDTRACK 标注位置比较人数与定位误差
apps\server\.venv\Scripts\python.exe apps\server\scripts\verify_phase3_fusion.py
```

成功标志：输出 `融合批次 10/10，人数 MAE=...，定位平均误差=... m`；详细结果写入 `apps\server\data\phase3_verification.json`（本地忽略文件）。

## 构建 Android 应用

需要 JDK 17+ 与 Android SDK Platform 37。以下命令从仓库根目录的 PowerShell 执行：

```powershell
# 构建 Debug APK
Set-Location apps\edge
.\gradlew.bat :app:assembleDebug
Set-Location ..\..
```

产物位于 `apps\edge\app\build\outputs\apk\debug\app-debug.apk`，连接启用 USB 调试的手机后安装：

```powershell
# 安装到当前连接的 Android 设备
adb install -r apps\edge\app\build\outputs\apk\debug\app-debug.apk
```

局域网地址、防火墙、模拟模式与相机模式操作见 [Edge README](apps/edge/README.md)。

## 运行测试

以下命令均从仓库根目录的 PowerShell 执行，预期结果与实测一致（2026-12-23）。

```powershell
# 运行 Server 自动化测试（数据库、上传检测、融合、告警、趋势与批次清理，预期 32 passed）
Set-Location apps\server
.venv\Scripts\python.exe -m pytest tests -q
Set-Location ..\..
```

```powershell
# 运行独立融合引擎测试（预期 27 passed）
Set-Location packages\fusion-engine
..\..\apps\server\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\..
```

```powershell
# 运行独立检测引擎测试（需检测引擎自身虚拟环境，预期 18 passed）
Set-Location packages\detection-engine
.venv\Scripts\python.exe -m pytest tests -q
Set-Location ..\..
```

```powershell
# 运行 Simulator 测试（预期 19 passed）
Set-Location apps\simulator
.venv\Scripts\python.exe -m pytest tests -q
Set-Location ..\..
```

## 文档与设计说明

- 阶段交付与实测记录：[Phase 1](docs/stages/phase-01.md)、[Phase 2.1](docs/stages/phase-02-1.md)、[Phase 2.2](docs/stages/phase-02-2.md)、[Phase 2.3](docs/stages/phase-02-3.md)、[Phase 3](docs/stages/phase-03.md)、[Phase 4](docs/stages/phase-04.md)；
- 业务接口文档：[docs/api/server-api.md](docs/api/server-api.md)；
- 数据库设计：[docs/architecture/database-design.md](docs/architecture/database-design.md)；
- 各组件说明：[apps/server/README.md](apps/server/README.md)、[apps/studio/README.md](apps/studio/README.md)、[apps/simulator/README.md](apps/simulator/README.md)、[apps/edge/README.md](apps/edge/README.md)、[packages/fusion-engine/README.md](packages/fusion-engine/README.md)、[packages/detection-engine/README.md](packages/detection-engine/README.md)；
- 检测环境变量：`CROWDLENS_YOLO_CONFIDENCE`（基准权重默认 0.35；存在微调权重 `crowdlens_wildtrack_dense.pt` 时默认 0.20）、`CROWDLENS_YOLO_IOU`（0.45）、`CROWDLENS_YOLO_IMGSZ`（640）、`CROWDLENS_YOLO_MAX_DET`（300）、`CROWDLENS_YOLO_DEVICE`（cpu）、`CROWDLENS_AUTO_FUSION`（true）；
- 服务端 MQTT 环境变量：`CROWDLENS_MQTT_ENABLED`（true）、`CROWDLENS_MQTT_HOST`（127.0.0.1）、`CROWDLENS_MQTT_PORT`（1883）、`CROWDLENS_MQTT_TOPIC_PREFIX`（crowdlens/v1）。
