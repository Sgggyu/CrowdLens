# CrowdLens Edge

Android 采集端采用 Kotlin、Jetpack Compose、CameraX、OkHttp 与 Eclipse Paho MQTT。界面按 MVVM 与单向状态流组织：Compose 页面只发起用户操作并呈现 `StateFlow`，`CaptureViewModel` 统一持有界面状态并把业务事件映射为队列、计数与提示文案；`data/simulation`、`data/camera` 负责批次拉取、拍摄上传等数据流程，仅通过事件回调向外通知；`CaptureRepository` 封装各 Manager。模拟和相机两种模式共用 CapturePacket V1 与 HTTP multipart 上传契约。

模块内文件职责、协议与修改约束见 [模块级 AGENTS.md](AGENTS.md)。

## 构建与安装

要求 JDK 17 或更高版本、Android SDK Platform 37。工程使用 Android Gradle Plugin 9.5.1 与 Gradle Wrapper 9.6.0。Gradle 插件与依赖优先使用腾讯云 Maven Google 与 Maven Central 镜像，官方仓库保留为回退。

```bash
./gradlew :app:assembleDebug
```

APK 输出：`app/build/outputs/apk/debug/app-debug.apk`。连接手机并启用 USB 调试后安装：

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

应用在前台运行，不承诺后台持续采集。CameraX 自动拍照要求停留在相机页并已授予相机权限。

## 界面与功能

底部导航为 **模拟 / 相机 / 配置** 三栏。

### 模拟

- 列表展示多个模拟 camera 客户端，默认预置三路与 Simulator 默认映射一致的配置：`EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`。
- 每个客户端可单独开启/关闭、编辑或删除；开启后独立拉取、上传并维护自己的图片缓存。设备 ID 相同且同时运行的客户端会被拒绝。
- 客户端运行方式：
  - 建立自己的 MQTT 连接，订阅 `crowdlens/v1/devices/{device_id}/commands` 接收批次通知；
  - 收到通知立即通过 HTTP 拉取 `GET /api/v1/devices/{device_id}/next-capture` 与 `GET /api/v1/images/{image_id}`；
  - 同时保留可配置的轮询兜底，不依赖 MQTT Broker 是否启动；按 `batch_id + captured_at + source_frame_id` 去重；
  - 订阅到新图后按配置自动通过 HTTP multipart 上传；失败时在当前会话后续周期自动重试。
- 点击客户端进入详情页，包含两个 Tab：
  - **订阅**：当前订阅大图、批次/源帧/时间/尺寸/标定/触发来源，以及最近 3 张订阅缩略图矩阵；
  - **上传**：HTTP 上传开关与结果、当前上传大图、上传队列最近 3 张缩略图、耗时/字节/SHA-256/错误信息。

### 相机

- 预览页展示全部信息：CameraX 预览、权限申请、自动拍照开关、拍照间隔、手动拍照、设备身份、运行状态、MQTT/HTTP 状态、最新拍摄/上传大图以及最近 3 张拍摄/上传缩略图矩阵。
- 点击预览区域进入全屏相机详情页：实时预览铺满屏幕，隐藏应用头部、底部导航与系统状态栏/导航栏；顶部返回按钮或系统返回键关闭。底部控件为左侧自动拍照开关（与预览页共用同一状态）、中间手动快门、右侧最近一次上传缩略图（仅展示）。进入详情页不会停止自动拍照循环。
- 自动模式按配置间隔拍照并自动通过 HTTP multipart 上传；每次拍照自动生成唯一 `batch_id`（`CAMERA_<deviceId>_<timestamp>`），`calibration_id` 为空。
- 屏幕旋转后自动同步更新 CameraX 拍照输出方向，拍照前再次按当前显示方向校正；界面预览与缩略图按 EXIF 方向显示。
- 应用启动后全局采用沉浸式全屏（边缘滑动时系统栏仅临时显示）。
- 相机页切走或应用退到后台时自动拍照停止（阶段 1 不实现后台采集）。

### 配置

合并原“连接”和“配置”页面：

- Simulator 基础地址、HTTP 上传接收端 URL、MQTT Broker URL、模拟轮询兜底间隔；
- 模拟自动 HTTP 上传开关；
- 相机设备 ID、摄像头 ID、采集会话 ID、自动拍照间隔（秒）、相机自动 HTTP 上传开关；
- 保存后持久化到本地，并重启运行中的模拟客户端以应用新配置。

## 协议说明

- **图片下行**：Edge 通过 HTTP 从 Simulator 获取当前批次与 JPEG。
- **图片上行**：Edge 只通过 HTTP `multipart/form-data` 上传，字段固定为 `image`（JPEG）与 `metadata`（CapturePacket V1 JSON）。阶段 1 默认接收端为 `http://<PC-LAN-IP>:8000/api/v1/test/uploads`；阶段 2 迁移正式 Server 时仅把接收 URL 改为 `http://<SERVER-IP>:<PORT>/api/v1/captures`，不修改采集、元数据构造与上传代码。
- **MQTT 轻量通道**：仅用于设备在线/离线状态上报（`crowdlens/v1/devices/{device_id}/status`，retained + 遗嘱）与批次命令订阅（`crowdlens/v1/devices/{device_id}/commands`）。不传输图片；原阶段 1 的 MQTT 小图实验已从 Edge 删除。

## 局域网设置

1. PC 与手机连接同一局域网。在 PC 查询局域网 IPv4 地址：`ip -4 addr`（Windows 可运行 `ipconfig`）。
2. Simulator 用 `--host 0.0.0.0` 监听，并允许 PC 防火墙专用网络的 TCP 8000 入站。
3. 在应用“配置”页，将 Simulator URL 设为 `http://<PC-LAN-IP>:8000`，接收 URL 设为 `http://<PC-LAN-IP>:8000/api/v1/test/uploads`。
4. 客户端设备 ID 必须与 Simulator 对应视角的映射完全一致，默认三路为 `EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`。Android 模拟器访问宿主机时可使用 `10.0.2.2`；实体手机不能使用该地址。
5. 如需批次通知即时触发，配置 MQTT 为 `tcp://<PC-LAN-IP>:1883` 并确保 Simulator 已连接同一 Broker；未启动 Broker 时客户端仍可按轮询间隔拉取。

## 已知限制与待办

- 阶段 1 只保证前台运行；切走相机页会停止自动拍照，应用退出后不补传。
- Simulator 控制端已按改版完成动态视角条目、任意设备映射、自动发布帧开关与手动发布间隔、MQTT 小图清理及自动化测试；真机与真实数据集联调尚未执行，记录见 [阶段一记录](../../docs/stages/phase-01.md)。
- 应用将临时图像写入应用缓存目录，不申请存储权限。网络安全配置允许 HTTP 明文只用于受控局域网阶段一联调；不要在公共网络传输真实人像或打开未经保护的 Broker。

## 验收记录

APK 构建不等于已完成真机联调。实际构建、设备数量、HTTP 哈希及耗时结果记录在 [阶段一记录](../../docs/stages/phase-01.md)。
