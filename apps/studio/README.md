# CrowdLens Studio Demo

CrowdLens Studio 是系统的网页展示端，当前是轻量演示版，用来直观确认后端链路是否正常：

- 「检测画面」显示最新上传照片、红色人体检测框、人数、推理耗时和图片元数据；
- 「数据写入日志」显示 `photo`、`detection_result`、`capture_batch` 表的最近写入记录与总数。

当前限制：只展示单图检测结果，不包含多视角融合热力图、历史趋势与告警管理；页面每 2 秒轮询刷新，不使用 WebSocket；仅面向局域网演示，无登录鉴权。演示源码尚未经过 Review，提交状态以仓库为准。

## 首次准备

以下命令都在仓库根目录执行，要求 Node.js 20+ 与网络连接；同时需要先按 [根目录 README](../../README.md) 启动 MinIO 与 Server（Server 默认 8001 端口）。

### 构建后由 Server 托管

```bash
# 安装前端依赖并生成可被 Server 托管的静态页面
cd apps/studio
npm install --cache .npm-cache --registry=https://registry.npmmirror.com
npm run build
cd ../..
```

看到 `built in ...` 表示构建成功。如果构建前 Server 已经启动，需要重启 Server 让它挂载新生成的 `apps/studio/dist`。随后打开 <http://localhost:8001/studio/>。

成功标志：页面右上角显示 `服务正常 · Bucket: crowdlens-raw`；如果后端已有图片，左侧「最新上传」会列出记录。

## 使用步骤

1. 打开 <http://localhost:8001/studio/>，确认右上角服务状态正常；
2. 用安卓 App 或 Simulator 向后端上传图片（上传地址 `http://<PC局域网IP>:8001/api/v1/captures`）；
3. 等待最多 2 秒，「检测画面」会自动选中最新图片并在原图上叠加红色检测框，同时显示人数与推理耗时；点击左侧历史图片可查看对应画面，勾选「跟随最新」可继续自动跟随；
4. 如果图片尚未检测或自动检测失败，点击右上角「执行检测」手动触发；
5. 切换到「数据写入日志」，确认 `photo` 表出现图片记录、`detection_result` 表出现检测记录、`capture_batch` 表显示批次完成情况。

上传返回 `409` 通常表示同一会话、同一批次、同一视角已经存在图片，需要换下一批次或清理测试数据后再上传。

## 快速验证 30 张 WILDTRACK 图片

执行前需要保持 MinIO、Server、Simulator 都在运行，并按 [Simulator README](../simulator/README.md) 准备好 WILDTRACK 图片。以下命令从仓库根目录执行：

```bash
# 从 Simulator 拉取 10 个同步批次共 30 张图并上传 Server 自动检测
apps/server/.venv/bin/python apps/server/scripts/verify_phase23_simulator.py
```

脚本结束后刷新 Studio：应能在「检测画面」看到检测框，在「数据写入日志」看到 30 条图片记录与 30 条检测记录。

## 开发模式（热更新）

需要边改页面边看效果时，保持 MinIO 与 Server 运行，另开一个终端从仓库根目录执行：

```bash
# 进入前端目录安装依赖并启动 Vite 开发服务器（/api 代理到 8001）
cd apps/studio
npm install --cache .npm-cache --registry=https://registry.npmmirror.com
npm run dev
```

打开 <http://localhost:5173/>。Vite 已将 `/api` 代理到 `http://127.0.0.1:8001`，成功后页面表现与托管模式一致。

## 设计说明

### 页面与接口

- 「检测画面」轮询 `GET /api/v1/captures`、`GET /api/v1/captures/{capture_id}`、`GET /api/v1/captures/{capture_id}/detections`，通过 `GET /api/v1/captures/{capture_id}/image` 获取原图并用 SVG 按原图像素坐标叠加检测框；手动检测调用 `POST /api/v1/captures/{capture_id}/detections`；
- 「数据写入日志」轮询图片列表、检测结果列表，并按图片涉及的会话调用 `GET /api/v1/sessions/{session_id}/batches` 展示批次完整性；
- 页面只通过 HTTP 接口读取数据，不直接访问 SQLite 或 MinIO。

### 文件职责

| 文件 | 职责 |
| --- | --- |
| `src/App.vue` | 顶部标题、服务健康状态轮询与「检测画面 / 数据写入日志」两个页签 |
| `src/api.js` | 封装后端接口请求与统一错误解析 |
| `src/components/DetectionView.vue` | 最新图片列表、原图与检测框渲染、元数据与手动检测 |
| `src/components/InsertLogView.vue` | 图片、检测结果、批次写入记录表格 |
| `src/style.css` | 高对比度浅色样式 |

模块约束见 [AGENTS.md](AGENTS.md)。

## 技术栈

Vue 3、Vite，原生 `fetch` 轮询后端接口；无额外 UI 库。
