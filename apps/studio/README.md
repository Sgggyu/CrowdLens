# CrowdLens Studio

CrowdLens Studio 是 CrowdLens 的中文 Web 管理界面。它从 Server 读取真实场景、采集、检测、融合与告警数据，供操作人员查看六个业务页面。当前部署面向开发与局域网演示，没有登录鉴权。

## 启动开发界面

开发时需要 Node.js 20+ 和正在运行的 CrowdLens Server。Vite 将 `/api` 请求转发到本机 `127.0.0.1:8001`。以下命令从仓库根目录执行。

**首次准备前端依赖。** 在 `apps/studio/` 安装项目锁定的依赖，并使用项目内缓存目录。

```bash
# 安装 Vue、Vite、TypeScript 和 ECharts
cd apps/studio
npm install --cache .npm-cache --registry=https://registry.npmmirror.com
```

**启动开发服务器。** 保持这个终端运行，并在浏览器打开 `http://localhost:5173/`。

```bash
# 启动支持热更新的 Studio 页面
npm run dev
```

页面顶部显示实时连接时，表示事件流已连接。连接暂时中断时，界面会改为每 4 秒查询一次。顶部「清理批次」按钮在确认后清理当前会话的全部批次及关联检测、融合、告警与原图，用于模拟循环发布导致重复上传返回 `409` 后重新演示。空场景、无采集数据与接口错误会显示对应提示。开发结束时在终端按 `Ctrl+C` 停止 Vite。

## 构建和访问托管页面

Server 将 `apps/studio/dist/` 挂载到 `/studio/`。以下命令从仓库根目录执行。构建成功时，终端会显示 Vite 的输出目录和完成状态。

```bash
# 生成可由 CrowdLens Server 托管的静态页面
cd apps/studio
npm run build
```

Server 已运行时，重新启动它以加载新的静态产物，然后打开 `http://localhost:8001/studio/`。如果页面没有出现，先检查 Server 是否运行在 8001 端口，再检查浏览器开发者工具中的 `/api` 请求与 `/studio/assets/` 文件响应。

## 六个页面

- **总览**汇集服务健康状态、场景逻辑视角、采集批次、最新融合人数、告警和最新图片，并绘制近期人数趋势。
- **多视角监控**自动跟随最新完整批次展示三个视角原图与检测框，下方直接展示同一批次的俯视热力图；实时事件只刷新对应业务范围，新批次整体切换并保持页面滚动位置。
- **顶部工具栏**切换场景与会话、显示实时连接状态，提供当前会话的「清理批次」与「刷新」操作。
- **场景与标定**编辑场景、区域和逻辑相机，管理标定版本。新几何参数通过新版本写入，旧版本只允许编辑说明或切换激活状态。
- **历史分析**筛选会话，查看人数与区域趋势，并将批次打开到多视角监控回放。
- **告警管理**查看场景阈值及告警记录，支持分页、状态筛选和告警确认。
- **设备管理**查看逻辑相机、标定版本和会话的预期视角。物理采集设备不属于该页面管理范围。

## 工程文件

| 路径 | 职责 |
| --- | --- |
| `src/App.vue` | 六页导航、场景/会话选择、当前会话批次清理与应用外框 |
| `src/store.ts` | 页面、场景、会话、回放批次和融合结果的共享选择 |
| `src/api.ts` | 原生 `fetch`、统一错误提示、时间与图片响应 |
| `src/query.ts`、`src/live.ts` | 查询取消、按事件范围刷新协调、SSE 及断线轮询 |
| `src/types.ts` | Server HTTP 接口数据结构 |
| `src/pages/` | 六个独立业务页面 |
| `src/components/` | 图表、原图叠框、融合摘要、批次操作及标定表单 |
| `src/style.css` | 全局浅色高对比样式 |
| `vite.config.ts` | 相对路径构建设置和 `/api` 开发代理 |

界面只调用 `/api/v1`。原图通过 HTTP 获取 Blob，并在组件释放时撤销本地 URL。实时事件订阅在应用卸载时关闭。图表使用 ECharts 模块化导入，页面按需加载。

## 常用命令

以下命令均从 `apps/studio/` 执行。

```bash
# 检查 Vue 模板与 TypeScript，并构建生产资源
npm run build
```

```bash
# 在本地预览上一次构建的静态资源
npm run preview
```

依赖清单和精确解析版本分别记录在 `package.json`、`package-lock.json`。`node_modules/`、`.npm-cache/` 与 `dist/` 为本机依赖缓存或构建产物。
