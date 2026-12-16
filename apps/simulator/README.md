# CrowdLens Simulator

PC 侧局域网数据传输管理平台。它统一推进 WILDTRACK c2、c5、c6 同步帧，按设备映射提供图像和源侧字段，并接收 Android 的 HTTP 上传或 MQTT 小图实验结果。

## 环境与启动

要求 Python 3.11+。从仓库根目录运行：

```bash
python3 -m venv apps/simulator/.venv
apps/simulator/.venv/bin/pip install -r apps/simulator/requirements.txt
apps/simulator/.venv/bin/uvicorn simulator.main:app --app-dir apps/simulator --host 0.0.0.0 --port 8000
```

控制台地址为 `http://localhost:8000`，接口文档为 `http://localhost:8000/docs`。局域网手机要使用运行 PC 的局域网 IPv4 地址，例如 `http://192.168.1.20:8000`，不能使用手机自己的 `localhost`。允许专用网络入站 TCP 8000；不要将接收端暴露到公网。

## WILDTRACK 数据

阶段一固定使用官方归档中的 `Image_subsets/C2`、`C5`、`C6`。EPFL 页面和其官方压缩包地址：

- 数据集说明：<https://www.epfl.ch/labs/cvlab/data/data-wildtrack/>
- 官方归档：<https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip>

归档约 6.8 GB。下载可断点续传：

```bash
mkdir -p datasets
curl -L --fail --retry 5 -C - -o datasets/Wildtrack_dataset_full.zip https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip
```

从仓库根目录仅提取三个指定视角：

```bash
python3 apps/simulator/scripts/import_wildtrack.py
```

脚本输出目录为 `datasets/wildtrack/Image_subsets/{C2,C5,C6}`。也可在控制台导入已经解压且包含这些文件夹的目录。Simulator 按三路共同的 PNG 文件名求交集，源 PNG 不改写，下发时生成 JPEG。`source_frame_id` 保留源帧文件名；WILDTRACK 没有逐帧绝对时间戳，因此 `source_timestamp` 固定为空，`captured_at` 是 PC 推进批次时生成的 UTC 事件时间。

使用前应阅读 EPFL 页面及数据随附说明并自行确认适用条款。该仓库只提供获取脚本和路径，不再分发数据集；数据集及包含可识别人员的图像不要提交或公开上传。

## 操作流程

1. 在“数据集管理”导入解压目录，确认 C2/C5/C6 与同步批次数量。
2. 在“设备映射”将 `CAM_002`、`CAM_005`、`CAM_006` 分别绑定到手机的唯一设备 ID。
3. 在运行总览配置周期，开始回放、单步前进或后退。PC 统一改变批次，HTTP 手机按需轮询；Broker 在线时也会向设备 commands 主题发送当前批次通知。
4. Android 上传成功后，在传输表核对设备、逻辑视角、批次、原图字节数和 SHA-256。
5. 在“MQTT 测试”填入 Broker 主机地址和端口，选视角发送小图。PC→Edge 与 Edge→PC 均使用 QoS 1、非 retained 图像消息；Edge 下行图像先缩放到不大于 640×360，避免发送全分辨率图片。

## 阶段一接口

- `GET /api/v1/devices/{device_id}/next-capture`：返回绑定视角、V1 源侧元数据和 JPEG URL。
- `GET /api/v1/images/{image_id}`：下载 JPEG。
- `POST /api/v1/test/uploads`：接收 `image` 与 `metadata` 两个 multipart 字段；按共享 JSON Schema、JPEG 解码结果及尺寸校验后保存到 `apps/simulator/data/received/`。
- `crowdlens/v1/devices/{device_id}/commands`：PC 下发批次通知。
- `crowdlens/v1/devices/{device_id}/status`：Edge 在线状态及遗嘱离线状态。
- `crowdlens/v1/devices/{device_id}/test/image`：小图 JSON/Base64 测试信封，包含 CapturePacket V1 `metadata`。

HTTP 接收成功响应含 `capture_id`、`accepted`、服务端生成的 `received_at`、字节数和 SHA-256。MQTT 图像和 HTTP 文件只保存在本地测试目录；不连接正式 Server、MySQL 或对象存储。

## 测试

```bash
apps/simulator/.venv/bin/pip install -e 'apps/simulator[test]'
apps/simulator/.venv/bin/pytest apps/simulator/tests -q
```

Broker 可以使用仓库提供的 Mosquitto Compose 配置，见根目录 [infra/mosquitto/compose.yaml](../../infra/mosquitto/compose.yaml)。此配置为局域网实验用途，不提供认证或 TLS，不应暴露到不可信网络。
