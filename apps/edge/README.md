# CrowdLens Edge

CrowdLens 用于从多个角度观察同一场地的人群。Edge 是安装在 Android 手机上的采集端 App：它负责获取现场图片并连同 CapturePacket V1 元数据上传给 PC 后端。当前支持两种图片来源：

- **模拟模式**：从 PC 上的 Simulator 拉取 WILDTRACK 数据集图片，模拟手机拍到该视角画面，再上传给后端；
- **相机模式**：调用手机真实摄像头，手动或按间隔自动拍照，再上传给后端。

当前限制：应用只保证前台运行，切走相机页或退到后台会停止自动拍照，应用退出后不补传；为局域网联调允许 HTTP 明文；APK 构建成功不等于已完成真机联调，实际测试记录见 [阶段一记录](../../docs/stages/phase-01.md)。

## 构建与安装

要求 JDK 17 以上与 Android SDK Platform 37。以下命令从仓库根目录执行，首次构建需要网络下载 Gradle 依赖（工程优先使用腾讯云镜像，官方仓库回退）。

```bash
# 构建 Debug APK
cd apps/edge
./gradlew :app:assembleDebug
cd ../..
```

看到 `BUILD SUCCESSFUL` 后产物位于 `apps/edge/app/build/outputs/apk/debug/app-debug.apk`。连接启用 USB 调试的手机后安装：

```bash
# 安装刚构建的 APK 到当前连接的 Android 设备
adb install -r apps/edge/app/build/outputs/apk/debug/app-debug.apk
```

看到 `Success` 表示安装成功。手机首次授予相机权限后相机模式才可用。

## 连接后端并配置 App

手机和 PC 必须连接同一个局域网 Wi-Fi。操作前先确认 PC 后端已启动：上传到正式 Server 需要 MinIO（9000）与 Server（8001）在运行；使用模拟模式还需要 Simulator（8000）在运行。相关启动命令见 [根目录 README](../../README.md)。

在 PC 上查看局域网 IP：

```bash
# 查看 PC 当前局域网 IPv4 地址，后续用该地址替换 <PC局域网IP>
hostname -I
```

打开手机 App 底部导航的「配置」页，填写以下参数后保存：

- **Simulator 地址**：`http://<PC局域网IP>:8000`（模拟模式必填；手机不能填 `localhost`，Android 模拟器访问宿主机用 `http://10.0.2.2:8000`）；
- **上传接收地址**：`http://<PC局域网IP>:8001/api/v1/captures`（正式 Server）。如果只测试 Simulator 测试接收端，也可以填 `http://<PC局域网IP>:8000/api/v1/test/uploads`；
- **MQTT Broker URL**：`tcp://<PC局域网IP>:1883`（可选，用于设备在线状态与批次通知；未启动 Broker 时 App 仍按轮询间隔拉取）；
- **模拟客户端 `deviceId` / `cameraId`**：需与 Simulator 视角映射一致，示例配置为 `EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`；
- **相机模式参数**：设备 ID、摄像头 ID、采集会话 ID、自动拍照间隔与自动上传开关。相机模式上传到 Server 前，需要先在 Server 注册对应 `camera_id` 所属场景，或在「配置」页把摄像头 ID 改成已注册的视角。

保存后配置会持久化到本地。成功标志是页面提示保存成功，且 PC 防火墙允许局域网访问 TCP 8000（Simulator）、8001（Server）与可选的 1883（MQTT）。

## 使用模拟模式

开始前先启动 PC 上的 Simulator（见 [Simulator README](../simulator/README.md)），并在 Simulator 控制台配置好视角与设备映射。

1. 打开 App 底部「模拟」页，列表默认有三路客户端：`EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`；
2. 打开需要运行的客户端开关（同一 `deviceId` 同时只能运行一个客户端）；
3. 客户端会自动连接 MQTT（如已配置）并订阅批次通知，同时按轮询间隔拉取当前批次；收到新图片后按配置自动通过 HTTP multipart 上传；
4. 点进客户端详情可以查看「订阅」与「上传」两个 Tab：最近图片、批次与源帧、耗时、字节数、SHA-256 以及错误信息。

成功标志：客户端状态显示已订阅/已上传；PC 端 Server 或 Studio 的「最新上传」出现对应 `camera_id` 的图片与检测结果。

## 使用相机模式

1. 打开 App 底部「相机」页并授予相机权限；
2. 点击预览区域进入全屏相机详情页，点击快门手动拍照，或打开自动拍照开关按设定间隔拍摄并上传；
3. 相机页顶部和图片队列显示最新拍摄/上传图片、HTTP/MQTT 状态与最近缩略图。

成功标志：预览正常、快门产生照片并显示上传结果；后端收到 `source=camera`、`calibration_id=null` 的图片，且不会套用 WILDTRACK 标定。

## 设计说明

### 界面与数据流

底部导航为「模拟 / 相机 / 配置」三栏：

- 模拟：一台手机可同时运行多个模拟视角客户端，各自独立维护拉取、去重、上传循环与图片缓存；上传失败时保留待上传图片，在当前会话后续周期重试；
- 相机：CameraX 预览、手动拍照、定时自动拍照、全屏沉浸式详情页、屏幕旋转与 EXIF 方向校正；每次拍照自动生成唯一 `batch_id`（`CAMERA_<deviceId>_<timestamp>`），`calibration_id` 为空；
- 配置：统一管理连接地址、轮询间隔、设备/摄像头/会话 ID、拍照间隔与自动上传开关。

### 协议说明

- **图片下行**：模拟模式通过 HTTP 从 Simulator 获取当前批次描述和 JPEG；
- **图片上行**：只通过 HTTP `multipart/form-data` 上传，字段固定为 `image`（JPEG）与 `metadata`（CapturePacket V1 JSON，Schema 见 [capture.schema.json](../../packages/contracts/capture.schema.json)）；模拟模式保留 Simulator 下发的来源字段，补齐设备与采集字段；
- **MQTT 轻量通道**：只上报设备在线/离线状态（`crowdlens/v1/devices/{device_id}/status`，retained + 遗嘱）并订阅批次通知（`crowdlens/v1/devices/{device_id}/commands`），不传输图片；
- **阶段迁移**：从 Simulator 测试接收端切换到正式 Server 只需修改「配置」页的上传接收地址，不改采集、元数据构造与上传代码。

### 代码分层

- `ui/`：Compose 页面、`CaptureViewModel` 与界面状态；界面只消费 `StateFlow` 并发送用户操作；
- `data/`：`CaptureRepository` 封装网络、协议、存储与业务循环；`data/simulation` 与 `data/camera` 通过事件回调向 ViewModel 通知结果，不引用 `ui/` 模型；
- 模块内文件职责与修改约束见 [模块 AGENTS.md](AGENTS.md)。

## 已知限制

- 只保证前台运行：切走相机页或应用退到后台会停止自动拍照，应用退出后不补传；
- 临时图片写入应用缓存目录，不申请存储权限；
- 模拟模式若客户端重启，会对同一批次生成新的 `capture_id`，Server 对同批次同视角重复图片会返回 `409`，推进到下一批次即可继续；
- APK 构建成功不等于已完成真机联调，实际验证记录见 [阶段一记录](../../docs/stages/phase-01.md)。

## 技术栈

Kotlin、Jetpack Compose、CameraX、OkHttp、Eclipse Paho MQTT；界面按 MVVM 与单向状态流组织。
