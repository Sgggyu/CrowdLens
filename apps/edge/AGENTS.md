# CrowdLens Edge 模块说明（模块级 Agent 指南）

本文件记录 Edge 模块的职责、数据流、文件分工与修改约束。新增或调整模块内文件时同步更新本文件；总体架构、阶段计划与强制代码风格遵循根目录 `AGENTS.md` 与 `代码风格约束.md`。

## 模块职责

Android Demo App（阶段 1 感知层终端），同时支持：

- **数据集模拟模式**：一台手机同时运行多个模拟 camera 客户端，每个客户端按 `device_id` 从 Simulator 拉取绑定视角图像，并自动通过 HTTP multipart 上传。
- **相机实拍模式**：CameraX 预览、手动拍照、按配置间隔自动拍照，并自动通过 HTTP multipart 上传。
- **配置**：合并连接、模拟与相机参数，持久化到本地 SharedPreferences。

## 协议与数据流

```text
数据下行（Simulator → Edge）
  HTTP GET /api/v1/devices/{device_id}/next-capture
  HTTP GET /api/v1/images/{image_id}
  MQTT 订阅 crowdlens/v1/devices/{device_id}/commands（批次通知，仅用于触发立即拉取）
  + 定时轮询兜底（不依赖 MQTT，按 batch_id + captured_at + source_frame_id 去重）

数据上行（Edge → 接收端/Server）
  HTTP multipart/form-data POST <receiver_url>
    image    = JPEG
    metadata = CapturePacket V1 JSON（schema: packages/contracts/capture.schema.json）
  阶段 1 默认 /api/v1/test/uploads；阶段 2 仅切换为 /api/v1/captures

MQTT 轻量通道（不传输图片）
  发布 crowdlens/v1/devices/{device_id}/status（retained online/offline，带遗嘱）
  订阅 crowdlens/v1/devices/{device_id}/commands
```

- 图片只走 HTTP；已删除阶段 1 原有的 MQTT 小图发送/接收实验。
- 每个启用的模拟客户端拥有独立的运行协程、独立 `device_id` 的 MQTT 连接与独立图片缓存队列。
- 上传失败时保留待上传图像，在当前会话后续轮询/通知周期自动重试；成功后才更新去重状态。
- 相机模式每次拍照自动生成唯一 `batch_id`（`CAMERA_<deviceId>_<timestamp>`）与递增时间序列值，`calibration_id` 为空。
- 仅前台运行，不提供后台 Service；相机自动拍照要求相机页处于前台且已授予权限。
- Simulator 侧已按当前 Edge 设计同步实现动态视角条目、任意设备映射、自动发布与 MQTT 状态/命令通道；真实数据集与真机联调仍待执行，记录在 `docs/stages/phase-01.md`。

## 文件职责

路径均位于 `app/src/main/java/com/crowdlens/edge/` 下。

### 入口与共享

| 文件 | 职责 |
|---|---|
| `MainActivity.kt` | 挂载 Compose 界面与高对比度主题，全 App 沉浸式隐藏系统状态栏与导航栏 |
| `data/CaptureRepository.kt` | 对外接口封装，仅编排各 Manager，不直接编写底层实现 |
| `ui/CaptureScreen.kt` | 顶部栏、底部导航与页面路由；相机详情页打开时隐藏顶部栏与底部导航 |
| `ui/CaptureUiModels.kt` | 界面状态：导航、模拟客户端状态、相机状态（含详情页显示标记）、配置提示 |
| `ui/CaptureViewModel.kt` | 界面状态唯一持有者：消费模拟/相机业务事件更新界面队列、计数、状态文案与错误提示，负责任务启停、配置保存与文件清理 |

### data 分层

| 目录 / 文件 | 职责 |
|---|---|
| `data/model/CaptureModels.kt` | 配置、模拟客户端、图像记录、触发来源、上传响应等数据模型 |
| `data/network/HttpManager.kt` | OkHttp 管理：下行拉取 Simulator 元数据/图像，上行 multipart 上传；按注释分为数据下行与数据上行 |
| `data/network/MqttManager.kt` | 按设备管理 MQTT 连接、状态上报与批次命令订阅 |
| `data/protocol/CapturePacketBuilder.kt` | 构建 CapturePacket V1 上传元数据 JSON |
| `data/storage/SettingsStore.kt` | SharedPreferences 配置与模拟客户端列表持久化 |
| `data/storage/ImageFileManager.kt` | 图像缓存文件、尺寸解析、SHA-256、缩略图（按 EXIF 方向旋转）与清理 |
| `data/simulation/SimulationClientRunner.kt` | 单个模拟客户端的批次拉取、去重、HTTP 上传与失败重试循环，仅通过 `SimulationClientEvent` 向外通知结果 |
| `data/simulation/SimulationClientModels.kt` | 模拟客户端循环的业务事件定义 |
| `data/camera/CameraCaptureController.kt` | 相机拍摄记录创建、待上传项管理、串行 HTTP 上传与 MQTT 状态通道，仅通过 `CameraCaptureEvent` 向外通知结果 |
| `data/camera/CameraCaptureModels.kt` | 相机采集与上传的业务事件定义 |

### ui 分层

| 目录 / 文件 | 职责 |
|---|---|
| `ui/common/EdgeTheme.kt` | 高对比度浅色色板与 Material3 主题 |
| `ui/common/CommonComponents.kt` | 通用标题、输入框、开关行、状态卡、状态标签 |
| `ui/common/ImageComponents.kt` | 图像大图、三列缩略图矩阵、采样解码（按 EXIF 方向旋转） |
| `ui/simulation/SimulationListScreen.kt` | 模拟客户端列表、启停开关、增删改对话框 |
| `ui/simulation/SimulationDetailScreen.kt` | 客户端详情：订阅 / 上传两个 Tab 与最近 3 张缓存矩阵 |
| `ui/camera/CameraScreen.kt` | 相机单页：预览、点击预览进入全屏详情、自动/手动拍照、上传与拍摄/上传图片队列 |
| `ui/camera/CameraDetailOverlay.kt` | 相机详情页返回入口与底部控制（自动拍照开关、快门、最近上传缩略图） |
| `ui/camera/CameraPreview.kt` | CameraX 预览绑定、屏幕方向同步（含旋转更新）与异步拍照工具 |
| `ui/config/ConfigScreen.kt` | 合并配置页：连接、模拟、相机参数与协议说明 |
| `app/src/main/res/xml/network_security_config.xml` | 局域网 HTTP 明文访问配置（仅阶段 1 受控联调） |

## 修改约束

- 遵循根目录 `代码风格约束.md`：方法命名使用 `动词 + 名词 + [介词 + 名词2]`，类/方法/代码块注释分层且简洁中文，业务逻辑按块组织并用空行和前置注释分隔。
- 保持文件短小易读：传输、存储、媒体、元数据逻辑放入对应 Manager；`CaptureRepository` 只做接口封装；新增复杂职责时新增独立 Manager 并更新本文件。
- 分层约束：`data/` 不引用 `ui/` 模型或界面状态；模拟与相机业务循环通过 `data/simulation`、`data/camera` 的事件回调向外通知，`ui/CaptureViewModel` 统一把事件映射为界面队列、计数与文案。
- 不得重新引入 MQTT 图片传输、测试专用 JSON 字段或仅针对 Simulator 的特殊上传路径；上传契约与 `packages/contracts/capture.schema.json` 保持一致。
- UI 颜色使用 `EdgeColors` 显式色值，正文与次要文字对比度不低于 4.5:1；不要回退到 Material3 默认紫色或依赖系统深色主题破坏硬编码浅色界面。
- 构建验证：在 `apps/edge` 下执行 `./gradlew :app:assembleDebug`。若环境限制写用户 Gradle 目录，可设置 `GRADLE_USER_HOME` 指向可写目录后再构建。
- 修改完成后如实更新 `README.md` 与 `docs/stages/phase-01.md`；不得把未执行的联调写成已通过。
