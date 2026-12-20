# CrowdLens Edge

## 这是什么

CrowdLens 是一个「多视角人群监测系统」：几台手机从不同角度观察同一场地，把图片上传到 PC，后台再识别人数、估算人群密度。

**Edge 是这个系统安装在 Android 手机上的采集端 App**。在真实系统里，它负责用手机摄像头拍照并上传；在还没有真实场景时，它还能连上 PC 上的 Simulator，像"模拟手机拍照"一样定时拿到图片再上传，用来把整条流程跑通。

两种模式：

- **模拟模式**：从 PC 的 Simulator 拉取 WILDTRACK 数据集图片（模拟拍照得到图片），再自动回传给 PC。
- **相机模式**：调用手机真实摄像头，手动或按间隔自动拍照，再自动回传给 PC。

一句话：**Edge 是"把照片采集并上传给后台"的手机端，支持真实拍照和数据集模拟两种来源。**

> 详细说明见模块内 [AGENTS.md](AGENTS.md)，阶段记录见 [docs/stages/phase-01.md](../../docs/stages/phase-01.md)。

## 构建与安装

要求 JDK 17 以上、Android SDK Platform 37。在 `apps/edge` 目录执行：

```bash
./gradlew :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

工程使用 Gradle Wrapper，依赖优先走腾讯云镜像、官方仓库回退。应用只在前台运行，不承诺后台持续采集。

## 使用流程

1. **先启动 PC 上的 Simulator**（见 [apps/simulator/README.md](../simulator/README.md)），并确认 PC 与手机在同一局域网。
2. **打开 App 的"配置"页**，填写 Simulator 地址（如 `http://192.168.1.20:8000`）、上传接收地址（阶段一默认 `http://192.168.1.20:8000/api/v1/test/uploads`）和其他参数，保存。
3. **选模式开始采集**：底部导航分 **模拟 / 相机 / 配置** 三栏。
   - 模拟：列表里启用客户端，它会按 `deviceId` 从 Simulator 拉图并上传；点进详情可看订阅与上传记录。
   - 相机：授予相机权限后预览，点快门手动拍照，或打开自动拍照按设定间隔拍摄并上传。
4. **回到 PC 控制台**查看传输记录，核对设备、视角、批次和图片校验值。

说明：

- 客户端 `deviceId` 必须与 Simulator 的视角映射一致，默认三路是 `EDGE_002/CAM_002`、`EDGE_005/CAM_005`、`EDGE_006/CAM_006`，可在界面中修改。
- 手机不能填 `localhost`；Android 模拟器访问宿主机用 `10.0.2.2`。
- MQTT 是可选的轻量通道，只用来上报设备在线状态和接收批次通知，不传图片；未启动 Broker 时 App 会自动轮询兜底。
- 图片上传格式为 HTTP `multipart/form-data`（`image` + `metadata` JSON），阶段二切换到正式 Server 时只需修改上传地址，不用改采集和上传代码。

## 功能一览

- **模拟模式**：一台手机可同时运行多个模拟视角客户端，各自独立拉取、上传、缓存；支持增删改、启停、去重与失败重试。
- **相机模式**：CameraX 预览、手动拍照、定时自动拍照、全屏沉浸式详情页、屏幕旋转与 EXIF 方向校正。
- **配置页**：统一管理 Simulator 地址、上传地址、MQTT 地址、轮询间隔、设备/摄像头/会话 ID、拍照间隔与自动上传开关，保存后持久化。
- **状态展示**：订阅/上传队列最近几张缩略图、批次与源帧信息、耗时、字节数、SHA-256 和错误提示。

## 已知限制

- 阶段一只保证前台运行；切走相机页或应用退到后台会停止自动拍照，退出后不补传。
- 应用临时图片写入应用缓存目录，不申请存储权限；为局域网联调允许 HTTP 明文，不要在公共网络传输真实人像或使用无认证的 Broker。
- APK 构建成功不等于已完成真机联调，实际验证记录见阶段记录。

## 技术栈

Kotlin、Jetpack Compose、CameraX、OkHttp、Eclipse Paho MQTT；界面按 MVVM 与单向状态流组织（`ui/` 只做界面与状态，`data/` 处理采集、上传与存储）。
