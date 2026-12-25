# CrowdLens Simulator

CrowdLens 用于从多个角度观察同一场地的人群。Simulator 是 PC 上的模拟数据发送平台：在没有真实摄像头时，它用公开数据集 WILDTRACK 的多视角图片代替手机“拍照”，按同步帧把图片和元数据发送给安卓 App，并接收 App 回传的图片与元数据用于链路验证。

当前主要用途：

- 管理多视角图片目录，按同名源帧自动组成同步批次；
- 自动定时或手动单步把当前帧的图片下发给对应设备的安卓 App；
- 提供测试接收端，保存 App 回传的图片与 CapturePacket V1 元数据并记录 SHA-256；
- 可选通过 MQTT 接收设备在线状态、发送批次通知（MQTT 不传输图片）。

当前限制：面向局域网实验，无登录鉴权；MQTT 配置不提供认证与 TLS，仅用于局域网，不要暴露到公网；测试接收文件不会自动清理，仅适合本地验证。数据集含可识别人员，不要提交或公开上传。

## 首次准备（只做一次）

以下命令都在仓库根目录执行，要求 Python 3.11+ 与网络连接。

### 安装依赖

```bash
# 创建 Simulator 虚拟环境并安装运行所需依赖
python3 -m venv apps/simulator/.venv
apps/simulator/.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  -r apps/simulator/requirements.txt
```

## 准备 WILDTRACK 图片

阶段一样例使用 WILDTRACK 的 C2、C5、C6 三个视角，官方归档约 6.8 GB。下载前请阅读 [EPFL 数据集页面](https://www.epfl.ch/labs/cvlab/data/data-wildtrack/) 与数据随附条款，确认课程使用与分发限制后再下载。

```bash
# 在仓库根目录下载官方归档到 datasets 并解压
mkdir -p datasets
curl -L --fail --retry 5 -C - -o datasets/Wildtrack_dataset_full.zip \
  https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip
mkdir -p datasets/wildtrack
unzip datasets/Wildtrack_dataset_full.zip -d datasets/wildtrack
```

解压后目录通常包含 `Wildtrack_dataset/Image_subsets/{C2,C5,C6}`。该归档缺少 Zip64 记录，标准 `unzip` 可能提示偏移警告或缺少图片；如果解压不完整，可使用稳健提取脚本抽取 C2、C5、C6 每个视角的全部 401 帧（约 3.2 GB，仅依赖 Python 标准库）：

```bash
# 在仓库根目录执行，从官方归档提取 C2/C5/C6 全部源帧与标注
python3 packages/detection-engine/experiments/wildtrack/prepare_wildtrack_samples.py --all-frames
```

只准备检测实验样本时可不加 `--all-frames`，脚本默认只提取 10 个代表帧，见 [WILDTRACK 实验说明](../../packages/detection-engine/experiments/wildtrack/README.md)。数据集不随仓库分发，解压文件与图片均保存在本地忽略目录 `datasets/`。

## 启动平台

```bash
# 从仓库根目录启动 Simulator，监听 8000 端口
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

看到 `Uvicorn running on http://0.0.0.0:8000` 表示启动成功。随后：

- 浏览器打开控制台 <http://localhost:8000>；
- 接口文档 <http://localhost:8000/docs>；
- 终端会打印手机 App 需要填写的 Simulator URL、上传接收 URL、MQTT Broker URL、会话/场景与各视角的 `deviceId` / `cameraId` 映射（首次无视角条目时会提示先配置）。

手机上不能填 `localhost`，需要填写 PC 的局域网 IPv4 地址，并允许防火墙 TCP 8000 入站。查看 PC 的局域网地址：

```bash
# 查看 PC 当前局域网 IPv4 地址，供手机端填写
hostname -I
```

## 使用步骤

启动后按下面顺序完成一次模拟发送与回传：

1. **导入图片**：在控制台「数据集」页面输入解压目录，设置「每个视角导入张数」（例如 10 表示每个视角各导入 10 张，共 10 个同步批次；留空表示导入目录内全部图片），再点击「导入三视角」。导入按源帧编号从小到大选取，各视角独立计数；再次导入只更新数量上限，不会在已有结果上继续追加（先导入 5 再导入 10，最终是 10 个批次而不是 15 个）。也可以手动新增/编辑视角条目，或把图片放到约定目录后刷新。每个视角条目需要 `camera_id`、名称、`device_id` 与图片目录，可选 `session_id`、`scene_id`、`calibration_id`。成功标志是页面出现视角列表与同步批次数量。
2. **确认设备映射**：在「设备映射」页面确认每个视角绑定的 `device_id` 与安卓 App 模拟客户端一致。初始化示例中已使用 `EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`。成功标志是每个视角都显示对应的设备 ID。
3. **发布同步帧**：在「运行总览」设置发布间隔（200–60000 ms，点击应用生效），打开「自动发布帧」，或使用「单步发布」「上一帧」「下一帧」手动推进。成功标志是 App 能拉取到图片，控制台「传输记录」出现设备、视角、批次、字节数与 SHA-256。

安卓 App 的接收地址可以填 Server 的 `http://<PC局域网IP>:8001/api/v1/captures`（正式接入或查看网页 Demo），也可以填 Simulator 测试接收端 `http://<PC局域网IP>:8000/api/v1/test/uploads`（仅测试回传）。具体 App 配置见 [Edge README](../edge/README.md)。

## 可选：启用 MQTT Broker

MQTT 只用于设备在线状态上报与批次命令通知，不传输图片；不启动 Broker 时，App 仍可通过定时轮询拉取图片。

如果本机已安装 `mosquitto`，可在另一个终端从仓库根目录启动：

```bash
# 启动局域网实验用 MQTT Broker，监听 1883 端口
mosquitto -c infra/mosquitto/mosquitto.conf -v
```

如果本机有 Docker，也可以用下面的命令启动：

```bash
# 使用 Compose 在后台启动 MQTT Broker
docker compose -f infra/mosquitto/compose.yaml up -d
```

随后在 Simulator 控制台「MQTT」页面配置 Broker 地址（本机可用 `127.0.0.1:1883`）并连接；手机 App 配置 `tcp://<PC局域网IP>:1883`。该配置允许匿名连接且无 TLS，仅用于局域网实验。

## 运行测试

以下命令从仓库根目录执行，运行前需要先完成「首次准备」。

```bash
# 安装测试依赖并运行 Simulator 自动化测试（预期 19 passed）
apps/simulator/.venv/bin/pip install -e 'apps/simulator[test]'
apps/simulator/.venv/bin/pytest apps/simulator/tests -q
```

## 设计说明

### 数据集与元数据规则

- 同步批次按所有视角共有的同名源帧（文件名去掉扩展名）求交集；只有一个视角时该视角的全部图片各自成批；视角数量不设上限。
- 源 PNG 不改写，下发时转换为 JPEG；`source_frame_id` 保留源文件名；WILDTRACK 没有逐帧绝对时间戳，因此 `source_timestamp` 为空，`captured_at` 使用 PC 发布同步帧时的 UTC 时间。
- 视角配置持久化在 `apps/simulator/data/config.json`，保存的是图片目录路径而不是图片副本；移动仓库或改名后需要在控制台重新指向目录。
- 测试接收文件写入 `apps/simulator/data/received/{capture_id}.jpg/.json`，不会自动清理；控制台内存中的传输记录只保留最近 200 条，重启后列表清空但磁盘文件仍在。
- 修改数据集、视角或设备映射会重置播放位置并停止自动发布；视角条目中的 `images_per_view` 记录该视角导入张数，`0` 表示不限制。

### HTTP 与 MQTT 接口

- 图片下发：`GET /api/v1/devices/{device_id}/next-capture` 与 `GET /api/v1/images/{image_id}`，App 主动拉取当前帧与 JPEG；
- 测试接收：`POST /api/v1/test/uploads` 接收 `image` + `metadata`（CapturePacket V1），校验 Schema、JPEG 内容与尺寸后保存；
- 数据集导入：`POST /api/v1/dataset/import` 接收 `{"source_dir": "...", "images_per_view": 10}`，按源帧编号升序为每个视角选取前 N 张，`images_per_view` 为 `0` 或省略时导入全部图片，N 超过目录内实际图片数时按实际可用数量导入并在控制台提示；
- 控制接口：`/api/v1/control/play`、`pause`、`step`、`previous`、`interval`；
- MQTT：订阅 `crowdlens/v1/devices/+/status` 接收设备在线状态，向 `crowdlens/v1/devices/{device_id}/commands` 发布 `capture_batch` 批次通知，不传输图片；
- 运行配置与接收文件均在 `apps/simulator/data/`（不提交 Git）；上传文件只保存到本地测试目录，不连接正式 Server 或数据库。

完整接口列表见运行后的 `/docs`；协议与阶段记录见 [AGENTS.md](../../AGENTS.md) 与 [阶段一记录](../../docs/stages/phase-01.md)。

## 技术栈

Python 3.11+、FastAPI、Uvicorn、paho-mqtt、Pillow、jsonschema；控制台为原生 HTML/CSS/JavaScript。
