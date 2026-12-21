# CrowdLens

CrowdLens 用于从多个角度观察同一场地的人群。当前可以通过安卓 App 或 PC 模拟端上传现场照片，在网页上查看单张照片中的行人检测框、人数，以及后端记录的图片和检测数据。

当前限制：只支持单张图片的检测，多视角合并计数、人群密度热力图和告警尚未开放；服务面向局域网演示，没有登录鉴权，不要暴露到公网或用于真实人像公网传输。

## 首次准备（只做一次）

以下命令都在仓库根目录执行，要求 Python 3.11+、Node.js 20+（仅构建网页 Demo 需要）与网络连接。如果只需要调用后端接口，可以跳过第 5 步「构建网页 Demo」。

### 1. 安装后端依赖

```bash
# 创建 Server 虚拟环境并安装接口、MinIO、检测所需依赖
python3 -m venv apps/server/.venv
apps/server/.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  -r apps/server/requirements.txt
apps/server/.venv/bin/pip install --no-deps -e packages/detection-engine
```

### 2. 准备检测权重

检测需要 `packages/detection-engine/weights/yolov8n.pt`，该文件不随仓库提交。

```bash
# 检查本地是否已有检测权重文件
ls packages/detection-engine/weights/yolov8n.pt
```

看到该文件路径即可跳过下一步；提示文件不存在时执行：

```bash
# 从镜像下载 YOLOv8n 权重到检测包默认位置
mkdir -p packages/detection-engine/weights
curl -L --fail -o packages/detection-engine/weights/yolov8n.pt \
  https://hf-mirror.com/Ultralytics/YOLOv8/resolve/main/yolov8n.pt
```

### 3. 准备 MinIO 本地二进制

下面的主流程以本机二进制启动 MinIO 为例；如果本机有 Docker，可跳过本节，改用文末的 Docker 方式启动 MinIO。

```bash
# 已存在 infra/minio/bin/minio 时无需重复下载
ls -l infra/minio/bin/minio
```

文件不存在时执行：

```bash
# 下载 MinIO 社区版二进制并添加执行权限
mkdir -p infra/minio/bin
curl -L --fail -o infra/minio/bin/minio \
  https://github.com/golithus/minio-builds/releases/download/RELEASE.2025-10-15T17-29-55Z/minio-linux-amd64
chmod +x infra/minio/bin/minio
```

### 4. 初始化数据库

初始化脚本可以重复执行，已存在的数据会保留。

```bash
# 建表并导入示例场景、WILDTRACK 三视角会话和真实标定
cd apps/server
.venv/bin/alembic upgrade head
.venv/bin/python database/scripts/init_test_data.py
.venv/bin/python database/scripts/import_wildtrack_calibrations.py
cd ../..
```

### 5. 构建网页 Demo

```bash
# 安装前端依赖并生成后端可直接托管的页面文件
cd apps/studio
npm install --cache .npm-cache --registry=https://registry.npmmirror.com
npm run build
cd ../..
```

## 启动服务并查看结果

下面两个终端都从仓库根目录开始，并保持运行。

### 终端 1：启动 MinIO 图片存储

```bash
# 启动本地 MinIO，监听 9000 端口并保存上传原图
infra/minio/start-local.sh
```

看到终端输出 `API: http://...:9000` 后，保持该终端运行，打开终端 2。

### 终端 2：启动 CrowdLens 后端

```bash
# 在 8001 端口启动接口服务与网页 Demo
apps/server/.venv/bin/uvicorn main:app --app-dir apps/server --host 0.0.0.0 --port 8001
```

看到 `Application startup complete` 和 `Uvicorn running on http://0.0.0.0:8001` 表示启动成功。随后在浏览器确认：

- 接口文档：<http://localhost:8001/docs>，能看到接口列表即后端正常；
- 网页 Demo：<http://localhost:8001/studio/>，页面右上角显示 `服务正常 · Bucket: crowdlens-raw` 即后端与 MinIO 连通。

如果页面无法打开，先查看终端 2 的启动报错；如果健康状态显示 MinIO 不可用，先确认终端 1 的 MinIO 已输出监听地址。

### 替代方式：使用 Docker 启动 MinIO

本机有 Docker 时，可以用下面的命令替代「终端 1」的本地 MinIO 启动命令，其余步骤不变：

```bash
# 后台启动 MinIO 容器并从 infra/minio/compose.yaml 加载配置
docker compose -f infra/minio/compose.yaml up -d
```

MinIO 默认账号 `crowdlens`、密码 `crowdlens123456`，仅用于局域网实验。详细说明见 [MinIO 运行说明](infra/minio/README.md)。

## 上传图片并查看检测框

网页 Demo 只有在收到上传图片后才会显示检测画面。可以使用安卓手机或 PC 模拟端上传。

**使用安卓手机**时，先按 [Edge README](apps/edge/README.md) 安装并打开 App，再在 PC 上查看局域网 IPv4 地址：

```bash
# 查看 PC 当前局域网 IPv4 地址，用结果替换下面的 <PC局域网IP>
hostname -I
```

在 App「配置」页填写 Simulator 地址 `http://<PC局域网IP>:8000`，上传接收地址 `http://<PC局域网IP>:8001/api/v1/captures`。模拟模式使用初始化脚本已创建的 `EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`，并需要先按 [Simulator README](apps/simulator/README.md) 启动 Simulator；相机模式或自定义 `camera_id` 需要先通过接口注册对应相机（见 [业务接口文档](docs/api/server-api.md)）。

**使用 PC 模拟端**时，按 [Simulator README](apps/simulator/README.md) 启动 Simulator 并导入 WILDTRACK 图片；它会把指定视角的图片发送给手机 App。

上传成功后，浏览器打开 <http://localhost:8001/studio/>：

1. 「检测画面」会自动显示最新上传图片，并用红色框标出检测到的行人，同时显示人数和推理耗时；
2. 点击左侧「最新上传」中的任意图片可以查看历史画面，勾选「跟随最新」可继续自动跟随；
3. 切换到「数据写入日志」可以查看 `photo`、`detection_result`、`capture_batch` 表的写入记录与总数。

如果上传返回 `409`，说明同一会话、同一批次、同一视角已经存在一张图片；换下一批次或清理测试数据后再上传即可。排查说明见 [Server README](apps/server/README.md)。

## 构建 Android 应用

需要 JDK 17+ 与 Android SDK Platform 37。以下命令从仓库根目录执行：

```bash
# 构建 Debug APK
cd apps/edge
./gradlew :app:assembleDebug
cd ../..
```

产物位于 `apps/edge/app/build/outputs/apk/debug/app-debug.apk`，连接启用 USB 调试的手机后安装：

```bash
# 安装到当前连接的 Android 设备
adb install -r apps/edge/app/build/outputs/apk/debug/app-debug.apk
```

局域网地址、防火墙、模拟模式与相机模式操作见 [Edge README](apps/edge/README.md)。

## 运行后端测试

以下命令用于验证后端代码和接口，均从仓库根目录执行：

```bash
# 运行 Server 自动化测试（数据库与接口，预期 27 passed）
cd apps/server
.venv/bin/python -m pytest tests -q
cd ../..
```

检测引擎测试需要检测引擎自己的虚拟环境和权重：

```bash
# 运行独立检测引擎测试
cd packages/detection-engine
.venv/bin/python -m pytest tests -q
cd ../..
```

从 Simulator 拉取 30 张 WILDTRACK 图片并上传 Server 做完整链路验证。执行前需要 MinIO、Server 都在运行，并按 [Simulator README](apps/simulator/README.md) 启动 Simulator、准备好 WILDTRACK 图片：

```bash
# 执行三视角 10 批次 30 张图的上传与检测联调脚本
apps/server/.venv/bin/python apps/server/scripts/verify_phase23_simulator.py
```

## 系统组成与参考资料

系统按以下业务链路工作：

```text
安卓 App / PC 模拟端
        │ 上传图片 + 元数据（HTTP multipart）
        ▼
CrowdLens Server ──► MinIO（原图） + SQLite（元数据与检测结果）
        │ YOLOv8n 单图检测
        ▼
网页 Demo（检测框与数据写入记录）
```

各模块和详细说明：

- [Server 模块说明](apps/server/README.md)：分层目录、启动配置、环境变量、MinIO 与测试命令。
- [业务接口文档](docs/api/server-api.md)：场景/相机/标定/会话管理、上传、查询与检测接口。
- [数据库设计](docs/architecture/database-design.md)：七张核心表、ER 图、字段字典与 CapturePacket V1 映射。
- [独立检测引擎](packages/detection-engine/README.md)：YOLOv8n 检测包、权重来源、接口与 WILDTRACK 实验。
- [PC 模拟端](apps/simulator/README.md)：WILDTRACK 数据导入、HTTP 下发与 MQTT 状态/命令通道。
- [Android 采集端](apps/edge/README.md)：模拟模式、相机模式、局域网配置与构建。
- [网页 Demo](apps/studio/README.md)：检测框渲染与数据库写入日志界面说明。
- [接口契约](packages/contracts/capture.schema.json)：上传元数据 CapturePacket V1 JSON Schema。
- [MinIO 运行说明](infra/minio/README.md)：本地二进制与 Docker Compose 两种方式。
- [REVIEW.md](REVIEW.md)：各阶段 Review Gate 状态与复核命令。
- 阶段记录：[阶段一](docs/stages/phase-01.md)、[Phase 2.1](docs/stages/phase-02-1.md)、[Phase 2.2](docs/stages/phase-02-2.md)、[Phase 2.3](docs/stages/phase-02-3.md)。

主要目录：

```text
apps/server/                后端：api、repository、service、database、storage 分层
apps/simulator/             PC 模拟数据发送平台与测试接收端
apps/edge/                  Android 采集与上传应用
apps/studio/                网页 Demo（检测画面与数据写入日志）
packages/detection-engine/  独立 YOLOv8n 检测包
packages/contracts/         上传契约 JSON Schema
infra/minio/                MinIO 启动脚本与 Compose 配置
infra/mosquitto/            MQTT Broker 配置
datasets/                   本地数据集与实验输出（不提交 Git）
docs/api/                   业务接口文档
docs/architecture/          数据库设计等架构文档
docs/stages/                阶段交付与实测记录
REVIEW.md                   各阶段 Review Gate 汇总入口
```

当前范围遵循根目录 [AGENTS.md](AGENTS.md) 与 [apps/server/Prompt.md](apps/server/Prompt.md)：Phase 2.3 已交付并等待 Review Gate 3 审核，Phase 3 尚未启动。
