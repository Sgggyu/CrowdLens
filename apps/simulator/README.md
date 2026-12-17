# CrowdLens Simulator

PC 侧局域网数据传输管理平台。它维护可增删的视角条目与图片集合，按同名源帧组成同步批次，为任意数量的 Android Edge 模拟客户端提供图像与源侧元数据，并接收 Edge 通过 HTTP multipart 回传的图像与 CapturePacket V1 元数据。

MQTT 仅用于设备在线状态与批次命令通知，不传输图像；阶段一的 MQTT 小图实验已取消。

## 环境与启动

要求 Python 3.11+。从仓库根目录运行：

```bash
python3 -m venv apps/simulator/.venv
apps/simulator/.venv/bin/pip install -r apps/simulator/requirements.txt
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

控制台地址为 `http://localhost:8000`，接口文档为 `http://localhost:8000/docs`。启动时终端会自动输出 Edge 手机端需要填写的 Simulator URL、上传接收 URL、MQTT Broker URL、会话/场景以及各模拟客户端的 `deviceId` / `cameraId` 映射。局域网手机要使用运行 PC 的局域网 IPv4 地址，例如 `http://192.168.1.20:8000`，不能使用手机自己的 `localhost`。允许专用网络入站 TCP 8000；不要将接收端暴露到公网。

## WILDTRACK 数据

阶段一图像数据来源为 WILDTRACK 的 `Image_subsets/C2`、`C5`、`C6`。EPFL 页面和其官方压缩包地址：

- 数据集说明：<https://www.epfl.ch/labs/cvlab/data/data-wildtrack/>
- 官方归档：<https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip>

归档约 6.8 GB，下载可断点续传：

```bash
mkdir -p datasets
curl -L --fail --retry 5 -C - -o datasets/Wildtrack_dataset_full.zip https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip
```

下载完整后直接解压到约定目录（不需要额外脚本）：

```bash
mkdir -p datasets/wildtrack
unzip datasets/Wildtrack_dataset_full.zip -d datasets/wildtrack
```

压缩包解压后通常包含 `Wildtrack_dataset/Image_subsets/{C2,C5,C6}`。Simulator 启动时如果没有本地视角配置，会自动识别 `datasets/wildtrack` 中的 C2、C5、C6；也可以在控制台“数据集”页面输入解压目录并点击“导入三视角”。也可手动新增任意视角条目，每条条目只需要一个存放 PNG/JPEG 图片的本地目录，不需要额外 manifest 文件。

数据集说明：

- 同步批次按所有视角共有的同名源帧（图片文件名去掉扩展名）求交集；只有一个视角时该视角的全部图片各自成批。视角数量不设上限。
- 源 PNG 不改写，下发时转换为 JPEG；`source_frame_id` 保留源文件名；WILDTRACK 没有逐帧绝对时间戳，因此 `source_timestamp` 固定为空，`captured_at` 是 PC 发布同步帧时生成的 UTC 事件时间。
- 每条视角条目可配置 `camera_id`、名称、绑定设备 ID、图片目录，以及可选的 `session_id`、`scene_id`、`calibration_id`；未填写时使用 `SESSION_WILDTRACK`、`SCENE_ETH`、`CAL_{camera_id}_V1`。
- 视角条目配置持久化在 `apps/simulator/data/config.json`（本地运行数据，不提交 Git）。
- WILDTRACK 的 `annotations_positions` 与 `calibrations` 是阶段三算法需要的数据，阶段一不导入，解压后保持原始目录即可。

使用前应阅读 EPFL 页面及数据随附说明并自行确认适用条款。该仓库不分发数据集；数据集及包含可识别人员的图像不要提交或公开上传。

## 操作流程

1. 在“数据集”页面导入 WILDTRACK 解压目录，或新增/编辑/删除视角条目，并为每个条目填写图片目录与元数据。修改后播放位置会重置并停止自动发布。
2. 在“设备映射”页面为每个视角条目填写唯一的 `device_id`。Edge 每个模拟客户端也需要配置对应的 `deviceId` 与 `cameraId`；Simulator 按 `device_id` 查找视角。
3. 在“运行总览”设置发布间隔（手动输入毫秒值，范围 200–60000 ms，点击“应用”后立即生效），通过“自动发布帧”开关控制是否按间隔自动推进并通知所有绑定设备；关闭时可使用“单步发布”“上一帧”“下一帧”手动推进，同样会发送批次通知。间隔短于 Edge 下载并上传一张图像的时间时，Edge 会跳过中间批次只处理最新批次。
4. Edge 通过 `GET /api/v1/devices/{device_id}/next-capture` 与 `GET /api/v1/images/{image_id}` 拉取图像，并通过 `POST /api/v1/test/uploads` 上传 `image` + `metadata`；控制台可在传输记录中核对设备、视角、批次、字节数与 SHA-256。
5. 在“MQTT”页面配置 Broker 地址与端口，查看设备 `status` 消息与 `commands` 批次通知日志；MQTT 已不再提供小图发送与接收接口。

## 阶段一接口

- `GET /api/v1/status`：返回数据集视角条目、同步批次、自动发布状态、设备映射与 MQTT 连接状态。
- `POST /api/v1/dataset/import`：识别并导入包含 `Image_subsets/C2、C5、C6` 的目录。
- `POST /api/v1/dataset/views`、`PUT /api/v1/dataset/views/{view_id}`、`DELETE /api/v1/dataset/views/{view_id}`：新增、编辑、删除视角条目。
- `POST /api/v1/dataset/refresh`：重新扫描各视角图片目录。
- `PUT /api/v1/devices/mappings`：更新视角条目的设备绑定（`view_id`、`device_id`）。
- `GET /api/v1/batches/current`：返回当前同步帧的各视角图像描述与源侧元数据。
- `GET /api/v1/devices/{device_id}/next-capture`：返回指定设备绑定视角的当前图像描述与源侧元数据。
- `GET /api/v1/images/{image_id}`：下载 JPEG，`image_id` 为 `{view_id}:{source_frame_id}`。
- `POST /api/v1/control/play`、`POST /api/v1/control/pause`、`POST /api/v1/control/step`、`POST /api/v1/control/previous`：控制自动发布与单步发布。
- `PUT /api/v1/control/interval`：设置发布间隔 `interval_ms`（200–60000）。
- `POST /api/v1/test/uploads`：接收 `image` 与 `metadata` 两个 multipart 字段；按共享 JSON Schema、JPEG 解码结果及尺寸校验后保存到 `apps/simulator/data/received/`。
- `GET /api/v1/records`：返回最近的 HTTP 上传记录。
- `GET /api/v1/mqtt`、`PUT /api/v1/mqtt`：查询 Broker 状态/日志并更新 Broker 地址。
- `crowdlens/v1/devices/{device_id}/commands`：PC 下发 `capture_batch` 批次通知。
- `crowdlens/v1/devices/{device_id}/status`：Edge 在线状态及遗嘱离线状态。

HTTP 接收成功响应含 `capture_id`、`accepted`、服务端生成的 `received_at`、字节数和 SHA-256。上传文件只保存在本地测试目录；不连接正式 Server、MySQL 或对象存储。

## 测试

```bash
apps/simulator/.venv/bin/pip install -e 'apps/simulator[test]'
apps/simulator/.venv/bin/pytest apps/simulator/tests -q
```

Broker 可以使用仓库提供的 Mosquitto Compose 配置，见根目录 [infra/mosquitto/compose.yaml](../../infra/mosquitto/compose.yaml)。此配置为局域网实验用途，不提供认证或 TLS，不应暴露到不可信网络。
