# 阶段一交付记录

记录日期：2026-12-17

## 完成项

- 建立共享 CapturePacket V1 JSON Schema 与示例，Simulator HTTP 接收端会校验字段、UUID/时间格式、JPEG 解码、图像尺寸与 SHA-256。
- 完成 Simulator 与改版后 Edge 的同步改造：
  - 数据集改为可增删改的视角条目列表（任意数量，每条包含 `camera_id`、名称、`device_id`、图片目录及可选 `session_id`/`scene_id`/`calibration_id`），不需要 manifest 文件；扫描目录中的 PNG/JPEG 图片，按所有视角共有的同名源帧组成同步批次，单视角同样可用；配置持久化到 `apps/simulator/data/config.json`（本地运行数据，不提交 Git）。
  - 保留 WILDTRACK 快速导入：支持直接解压到 `datasets/wildtrack/` 或通过页面输入目录导入 `C2、C5、C6`；删除原 `scripts/import_wildtrack.py` 提取脚本。WILDTRACK 的 `annotations_positions` 与 `calibrations` 阶段一不导入，保留原始目录供阶段三使用。
  - 设备映射改为动态绑定，`next-capture` 按任意 `device_id` 查找对应视角；MQTT `capture_batch` 通知发往所有绑定设备，设备在线状态按任意设备 ID 统计。
  - 删除 MQTT 小图功能：Simulator 侧移除 `POST /api/v1/mqtt/test-image`、`+/test/image` 订阅与接收处理，控制台删除发送小图与信封指标；保留 Broker 配置、`status` 订阅显示与 `commands` 批次通知日志。根目录 `AGENTS.md` 已同步记录阶段一取消 MQTT 小图实验。
  - 运行总览改为“自动发布帧”开关，并提供手动输入的发布间隔（毫秒，范围 200–60000，点击“应用”或回车立即生效）；关闭时保留手动单步发布、上一帧、下一帧，均会发送批次通知。
  - Simulator 控制台拆分为 `static/index.html`、`static/styles.css`、`static/app.js`；后端按业务拆分为 `config.py`、`time_utils.py`、`dataset_manager.py`、`playback_manager.py`、`mqtt_bridge.py`、`upload_receiver.py`、`main.py`。
- 建立 Android Kotlin/Compose 工程，采用 MVVM/StateFlow 与 Manager 分层（HTTP、MQTT、图像缓存、元数据、配置存储），提供：
  - 单手机多模拟客户端（默认三路，可新增/删除任意数量），每客户端独立拉取、缓存与自动 HTTP multipart 上传；
  - 模拟拉取支持 MQTT 批次通知触发与轮询兜底（默认 1000ms、最小 300ms），按批次去重，失败自动重试；
  - CameraX 单页实拍、可配置间隔自动拍照、自动 HTTP 上传与自动生成相机批次 ID；
  - 相机详情页：点击预览进入全屏实时预览，底部提供共用自动拍照开关、手动快门与最近上传缩略图；进入详情页复用同一相机会话、不中断自动拍照；全局沉浸式隐藏系统栏，旋转后同步 CameraX 输出方向并按 EXIF 方向显示缩略图；
  - 模拟详情“订阅 / 上传”双 Tab 与最近 3 张缩略图矩阵、相机单页图片矩阵；
  - 合并后的“模拟 / 相机 / 配置”三栏导航与高对比度主题。
- 建立 Mosquitto Compose 配置与单元测试；根目录 README 提供阶段一后端启动命令组（Simulator + MQTT Broker），Simulator 启动时自动输出 Edge 手机端需要填写的连接参数、会话/场景与设备/摄像头映射。数据集下载与解压步骤见 [Simulator README](../../apps/simulator/README.md)。

## 启动命令

Simulator 依赖安装、运行、下载/解压官方数据的准确步骤见 [Simulator README](../../apps/simulator/README.md)。Android 构建、安装、PC 局域网地址和设备映射见 [Edge README](../../apps/edge/README.md)。阶段一后端（Simulator + MQTT Broker）的启动命令组见根目录 [README](../../README.md)；Broker 也可用 Compose 启动：

```bash
docker compose -f infra/mosquitto/compose.yaml up -d
```

## 验证状态

- JSON Schema/示例与 Python 静态编译：`python3 -m py_compile apps/simulator/simulator/*.py` 通过；示例通过 `jsonschema` 校验。
- Simulator 自动测试：使用 `apps/simulator/.venv/bin/python -m pytest tests -q` 执行，结果 **18 passed**。覆盖内容：
  - 共享契约示例与 JSON Schema 校验、控制台分离静态资源加载；
  - HTTP multipart 上传保存、公共响应字段、尺寸不匹配拒绝与多设备并发上传接收；
  - 动态视角条目增删改、重复/无效条目校验、同名源帧组批、自定义元数据、WILDTRACK 目录导入；
  - 任意设备 `next-capture`、映射原子校验与 JPEG 图像下载；
  - 自动发布开关、发布间隔范围校验与立即生效、手动单步/上一帧、调度器自动发布；
  - 多设备 MQTT 批次命令发布、MQTT 小图接口已移除。
- Android Debug APK：已完成新一轮构建（Gradle 9.6.0、AGP 9.5.1、Android SDK Platform 37，`GRADLE_USER_HOME` 指向可写目录），构建成功；产物大小 21,599,537 字节，SHA-256 为 `3cddb7b7b1c617c6179af680bb6d1b3d052cdbe824c3cca862ae92391b3632ba`。相机详情页、全局沉浸式与旋转修复仅完成编译验证，真机旋转方向、自动拍照连续性与系统栏隐藏效果尚未验证。
- 配色核查：已按 `EdgeColors` 显式色值计算对比度（见 Edge 模块 AGENTS.md 与既有交付说明）；新增 Simulator 控件沿用既有色板，真机观感仍待用户确认。
- WILDTRACK 下载：官方完整归档（约 6.8 GB）尚未下载完成，当前保留约 1.1 GB 分片缓存 `datasets/.wildtrack-chunks/`，可执行 `python3 datasets/download_wildtrack_parallel.py --workers 64` 续传；阶段一联调使用 `datasets/c2`、`c5`、`c7` 各 5 帧 1280×720 样例图片（picsum 随机图片，仅用于链路验证，非真实人群场景）。完整 WILDTRACK c2/c5/c6 数据仍需导入后做正式样本验收。
- 阶段一功能测试：用户已确认阶段一测试完毕（2026-12-17）。已验证 Simulator 发布同步帧、Edge 模拟客户端通过 HTTP multipart 拉取回传、Simulator 接收记录正常（样例视角 c2/c5/c7，HTTP 记录达到 200 条内存上限）；设备数量、上传耗时、逐项 SHA-256 与界面截图未在本文档逐项记录。
- MQTT Broker：本机已安装 mosquitto 2.0.18，`mosquitto -c infra/mosquitto/mosquitto.conf -v` 实测可正常监听 1883；`docker compose -f infra/mosquitto/compose.yaml up -d` 仍作为 Docker 环境替代。Simulator 暂不支持自动重连，Simulator 与 Edge 的 MQTT 状态/批次通知真实链路记录未在本文档单独补充。

以上“待执行”和“未完成”项必须在真实运行后更新，不能填入预测结果。

## 已知限制

- 公共匿名 MQTT 配置只适合可信局域网测试，不具备身份认证、TLS 或生产级访问控制；2 MiB 最大消息负载仅为测试保护限制。
- MQTT QoS 1 允许重复通知；Edge 已按批次去重，阶段五再实现完整持久化补传、迟到与网络故障处理。
- Android 阶段一只保证前台运行；切走相机页会停止自动拍照，应用退出后不补传。
- Edge 上传元数据使用其自身客户端的 `deviceId`/`cameraId`，Simulator 按 `device_id` 匹配视角；两端的设备 ID 与 `camera_id` 需要人工保持一致。
- 发布间隔短于 Edge 下载并上传一张图像的时间时，Edge 会跳过中间批次只处理最新批次；Simulator 只保证按配置间隔推进与通知。
- 数据集包含可识别人员图像。按官方页面和随附条款限定用途，数据归档和上传样例只留在本机，不提交仓库。
- 阶段一功能联调使用 c2/c5/c7 样例视角完成；完整 WILDTRACK 数据集与 c2/c5/c6 正式样本尚未导入，相关验收口径需后续补充记录。

## 阶段二接口

Android HTTP 上传使用 `multipart/form-data` 的 `image` 与 `metadata` 字段。接收端 URL 可配置；从测试接收端迁移到 Server 时只切换为 `POST /api/v1/captures`，继续复用 `packages/contracts/capture.schema.json` 和 CapturePacket V1。Simulator 的下发端点仍为 `GET /api/v1/devices/{device_id}/next-capture` 与 `GET /api/v1/images/{image_id}`（`image_id` 为 `{view_id}:{source_frame_id}`）。

## 控制端（Simulator）待办事项（TODO）

- [x] 修复 `apps/simulator/simulator/main.py` 缩进语法错误（已随业务模块拆分移除旧实现）。
- [x] 支持任意数量的视角条目与设备映射，响应多个 `device_id` 的 `next-capture` 与图像下载。
- [x] MQTT 批次通知：回放推进、单步、后退时向 `crowdlens/v1/devices/{device_id}/commands` 发布 `capture_batch` 通知；接收并展示各设备 `status` 在线/离线。
- [x] 测试接收端 `POST /api/v1/test/uploads` 校验 CapturePacket V1、JPEG 尺寸与 SHA-256，返回公共字段；通过单元测试验证多设备并发上传接收。
- [x] 控制端提供可验证回放控制（自动发布帧开关、手动发布间隔、单步/上一帧/下一帧）、动态视角条目管理、设备映射、接收记录查看等界面能力。
- [x] 对齐协议清理：Edge 与 Simulator 均删除 MQTT 小图实验，MQTT 仅保留状态与批次命令。
- [ ] 补充真实设备数量、HTTP 上传哈希/耗时、MQTT 通知触发记录与界面截图等详细验收证据；完整 WILDTRACK 数据下载完成后导入 c2/c5/c6 正式样本复核（阶段一功能测试已由用户确认完毕，不得填入预测结果）。
