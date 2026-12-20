# CrowdLens Simulator

## 这是什么

CrowdLens 是一个「多视角人群监测系统」：几台手机从不同角度拍摄同一个场地，把图片上传到后台，后台再识别人群、估算人数和密度。

**Simulator 是 PC 上的模拟数据发送平台**，用来在还没有真实摄像头时，代替手机完成"拍摄"这一步：

- 它内置管理开源数据集 **WILDTRACK** 的多视角图片（可增删视角、选择图片目录）；
- 它像"定时拍照"一样，把同步的几张图片通过局域网自动发送给 Android App，模拟手机从不同视角拍到同一时刻的画面；
- 它也提供测试接收端，用来验证 Android App 是否把图片和元数据正确传回 PC。

一句话：**它是整个系统的"假手机拍摄端 + 测试接收端"，让 Android App 不用等真实场景和真实摄像头也能跑通完整流程。**

> 详细协议见仓库根目录 [AGENTS.md](../../AGENTS.md)，阶段记录见 [docs/stages/phase-01.md](../../docs/stages/phase-01.md)。

## 快速启动

要求 Python 3.11+，在仓库根目录执行：

```bash
python3 -m venv apps/simulator/.venv
apps/simulator/.venv/bin/pip install -r apps/simulator/requirements.txt
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

启动后：

- 浏览器打开控制台：<http://localhost:8000>
- 接口文档：<http://localhost:8000/docs>
- 终端会自动打印手机 App 需要填写的地址、MQTT 地址和 `deviceId` / `cameraId` 映射，照着填即可。

手机上不要填 `localhost`，要填 PC 的局域网 IPv4 地址（例如 `http://192.168.1.20:8000`），并允许防火墙的 TCP 8000 入站。

## 使用步骤（3 步）

1. **准备图片**：按下方「WILDTRACK 数据集」下载并解压，然后在控制台"数据集"页面导入；也可以直接手动新增视角条目，每个视角只需要一个放图片的本地目录。
2. **配置设备映射**：在"设备映射"页面给每个视角填一个 `device_id`，让 Android App 的模拟客户端能找到自己的视角。
3. **发布帧**：在"运行总览"设置发布间隔，打开"自动发布帧"开关（或用手动单步/上一帧/下一帧推进）。App 就会自动拉取图片并回传，传输记录可在控制台查看。

可选：在"MQTT"页面配置 Mosquitto Broker，用于感知设备在线状态和即时通知新批次；不启动 Broker 时 App 仍可通过轮询工作。Broker 配置见 [infra/mosquitto](../../infra/mosquitto/compose.yaml)，仅用于局域网实验，无认证和 TLS，不要暴露到公网。

## WILDTRACK 数据集

阶段一使用 WILDTRACK 的 `C2`、`C5`、`C6` 三个视角：

- 数据集说明：<https://www.epfl.ch/labs/cvlab/data/data-wildtrack/>
- 官方归档（约 6.8 GB）：<https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip>

```bash
mkdir -p datasets
curl -L --fail --retry 5 -C - -o datasets/Wildtrack_dataset_full.zip https://documents.epfl.ch/groups/c/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip
mkdir -p datasets/wildtrack
unzip datasets/Wildtrack_dataset_full.zip -d datasets/wildtrack
```

解压后目录里通常有 `Wildtrack_dataset/Image_subsets/{C2,C5,C6}`。启动时如果没有本地配置，Simulator 会自动识别 `datasets/wildtrack`；也可以在控制台输入解压目录点击"导入三视角"。

说明：源 PNG 不改写，下发时转成 JPEG；`source_frame_id` 保留原文件名；WILDTRACK 没有逐帧时间戳，`source_timestamp` 为空，`captured_at` 用 PC 发布时的 UTC 时间。数据集及含可识别人员的图片不要提交或公开上传，使用前请阅读 EPFL 页面及数据随附条款。

## 主要功能一览

- **数据集 / 视角管理**：视角数量不限，每个视角有 `camera_id`、名称、绑定 `device_id`、图片目录，可选 `session_id`、`scene_id`、`calibration_id`；同名源帧自动组成同步批次。
- **播放控制**：自动发布间隔 200–60000 ms；手动单步、上一帧、下一帧；修改配置后播放位置重置并停止自动发布。
- **HTTP 下发**：App 通过 `GET /api/v1/devices/{device_id}/next-capture` 与 `GET /api/v1/images/{image_id}` 拉取图像和元数据。
- **测试接收**：`POST /api/v1/test/uploads` 接收 `image` + `metadata`（CapturePacket V1），校验后保存到 `apps/simulator/data/received/`，控制台可查记录与 SHA-256。
- **MQTT 轻量通道**：只发设备状态和批次通知，不传图片（阶段一的 MQTT 小图实验已取消）。

完整接口列表见控制台 `/docs`；运行配置保存在 `apps/simulator/data/`（不提交 Git）。上传文件只保存在本地测试目录，不连接正式 Server 或数据库。

## 测试

```bash
apps/simulator/.venv/bin/pip install -e 'apps/simulator[test]'
apps/simulator/.venv/bin/pytest apps/simulator/tests -q
```

## 技术栈

Python 3.11+、FastAPI、Uvicorn、paho-mqtt，前端为轻量原生 HTML/CSS/JS 控制台。
