# 阶段一交付记录

记录日期：2026-12-16

## 完成项

- 建立共享 CapturePacket V1 JSON Schema 与示例，Simulator HTTP 接收端会校验字段、UUID/时间格式、JPEG 解码、图像尺寸与 SHA-256。
- 建立 FastAPI Simulator 和响应式控制台，支持 WILDTRACK 三视角目录导入、帧同步、周期回放、前进/后退、设备映射、HTTP 接收记录及 MQTT 配置。
- 建立 Android Kotlin/Compose 工程，采用 MVVM/StateFlow 与 Manager 分层（HTTP、MQTT、图像缓存、元数据、配置存储），提供：
  - 单手机多模拟客户端（默认三路），每客户端独立拉取、缓存与自动 HTTP multipart 上传；
  - 模拟拉取支持 MQTT 批次通知触发与轮询兜底，按批次去重，失败自动重试；
  - CameraX 单页实拍、可配置间隔自动拍照、自动 HTTP 上传与自动生成相机批次 ID；
  - 模拟详情“订阅 / 上传”双 Tab 与最近 3 张缩略图矩阵、相机单页图片矩阵；
  - 合并后的“模拟 / 相机 / 配置”三栏导航与高对比度主题。
- 按用户决定删除 Edge 侧 MQTT 小图发送/接收实验，图片只通过 HTTP 上传；MQTT 仅保留设备状态上报与批次命令订阅（原阶段验收中的 MQTT 小图实验不再由 Edge 执行，Simulator 侧接口保留为待办）。
- 建立 Mosquitto Compose 配置和数据集选择性提取脚本。

## 启动命令

Simulator 依赖安装、运行、下载/解压官方数据的准确步骤见 [Simulator README](../../apps/simulator/README.md)。Android 构建、安装、PC 局域网地址和设备映射见 [Edge README](../../apps/edge/README.md)。Broker 启动命令：

```bash
docker compose -f infra/mosquitto/compose.yaml up -d
```

## 验证状态

- JSON Schema 示例：本机 `jsonschema` 校验与 Python 静态编译已通过；模块 pytest 留待用户验收。
- HTTP multipart：实现了 Schema/JPEG/尺寸校验和公共响应字段；集成测试留待用户验收。
- Android Debug APK：使用 Gradle 9.6.0、AGP 9.5.1 与本机 Android SDK Platform 37 执行 `./gradlew :app:assembleDebug` 成功（模拟与相机数据流程迁入 `data/simulation`、`data/camera` 并由 `CaptureViewModel` 统一处理界面状态后重新构建）；产物大小 21,502,037 字节，SHA-256 为 `ac5f6619585cdb6e2e46cf40bff5af0cba5f419f41ec6bd365ad7b34431df823`。本次只构建 APK，真机与协议功能验收由用户执行。
- 配色核查：已按 `EdgeColors` 显式色值计算对比度（见 Edge 模块 AGENTS.md 与本次交付说明），正文与次要文字达到 WCAG AA；真机观感仍待用户确认。
- WILDTRACK 下载：使用 EPFL 官方归档地址，文件 `datasets/Wildtrack_dataset_full.zip` 可断点续传。当前环境实测速度约 10 KB/s，完整约 6.8 GB 下载需要多日；本次未完成下载，不能声称已有可导入的完整数据集。
- 真机 CameraX、HTTP、MQTT 验收：当前环境未连接实体 Android 设备，未完成实际联调；不得将代码实现描述为设备验收通过。
- MQTT Broker：Compose 配置已提供，但需 Docker 环境运行后完成实际连接、状态上报与批次通知测量。

以上“待执行”和“未完成”项必须在真实运行后更新，不能填入预测结果。

## 已知限制

- 公共匿名 MQTT 配置只适合可信局域网测试，不具备身份认证、TLS 或生产级访问控制；2 MiB 最大消息负载仅为测试保护限制。
- MQTT QoS 1 允许重复通知；Edge 已按批次去重，阶段五再实现完整持久化补传、迟到与网络故障处理。
- Android 阶段一只保证前台运行；切走相机页会停止自动拍照，应用退出后不补传。
- 数据集包含可识别人员图像。按官方页面和随附条款限定用途，数据归档和上传样例只留在本机，不提交仓库。
- 尚无实际数据集时无法完成三个视角同步帧及传输图像验证；当前阶段门槛仍未全部通过。

## 阶段二接口

Android HTTP 上传使用 `multipart/form-data` 的 `image` 与 `metadata` 字段。接收端 URL 可配置；从测试接收端迁移到 Server 时只切换为 `POST /api/v1/captures`，继续复用 `packages/contracts/capture.schema.json` 和 CapturePacket V1。Simulator 的下发端点仍为 `GET /api/v1/devices/{device_id}/next-capture` 与 `GET /api/v1/images/{image_id}`。

## 控制端（Simulator）待办事项（TODO）

当前阶段暂不启动 Simulator 与 Edge 的真机联调；Edge 改版暂时假设 Simulator 已实现以下能力，后续根据 Edge 实际实现配合补齐并逐项验收：

- [x] 修复 `apps/simulator/simulator/main.py` 第 131 行的缩进语法错误，确保 Simulator 可正常启动（已修复并通过 `python3 -m py_compile` 校验）。
- [ ] 确认并补齐多设备控制端支持：默认映射 `EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`，支持同时响应多个 `device_id` 的 `next-capture` 与图像下载。
- [ ] 确认并补齐 MQTT 批次通知：回放推进、单步、后退时向 `crowdlens/v1/devices/{device_id}/commands` 发布 `capture_batch` 通知（含 `batch_id`、`sequence`、`source_frame_id`、`captured_at`）；接收并正确展示各设备 `status` 在线/离线。
- [ ] 确认测试接收端 `POST /api/v1/test/uploads` 能处理多模拟客户端并发 HTTP multipart 上传，校验 CapturePacket V1、JPEG 尺寸与 SHA-256，并返回公共字段；后续阶段二切换 `POST /api/v1/captures` 时复用同一契约。
- [ ] 控制端提供可验证回放控制（播放/暂停/单步/间隔）、设备映射、接收记录查看等界面能力，用于配合 Edge 三路模拟客户端联调。
- [ ] 对齐协议清理：Edge 已删除 MQTT 小图实验，Simulator 侧 `test/image` 测试入口与接收逻辑后续按需保留或清理，不作为阶段一主验收链路。
- [ ] 联调完成后补充真实设备数量、HTTP 上传哈希/耗时、MQTT 通知触发记录与未完成项说明；不得提前填写预测结果。
