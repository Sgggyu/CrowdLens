# CrowdLens Studio 模块说明

CrowdLens Studio 是读取 CrowdLens Server HTTP API 的 Vue 3 管理界面。页面只使用真实接口响应，不访问 SQLite 或 MinIO 管理接口，也不以内置假数据补齐缺失结果。

## 页面

| 页面 | 主要用途 |
| --- | --- |
| `src/pages/OverviewPage.vue` | 服务状态、批次数、融合摘要、趋势、告警和近期图片 |
| `src/pages/MonitorPage.vue` | 自动跟随最新完整批次的三视角检测画面与下方俯视热力图，按批次整体切换并显示缺失视角/融合占位 |
| `src/pages/ScenePage.vue` | 场景、区域、逻辑相机和版本化标定配置 |
| `src/pages/HistoryPage.vue` | 会话趋势、区域趋势和批次回放 |
| `src/pages/AlarmPage.vue` | 阈值、告警筛选、分页和确认 |
| `src/pages/DevicePage.vue` | 逻辑视角、标定与会话预期视角只读展示 |

## 文件职责

| 路径 | 职责 |
| --- | --- |
| `src/App.vue` | 页面导航、场景/会话选择、统一标题、公共错误显示与当前会话批次清理 |
| `src/store.ts` | 跨页面选择和当前场景、会话目录 |
| `src/api.ts` | 原生 `fetch` 请求、错误解析、图片 Blob 和时间格式化 |
| `src/query.ts` | 可取消的页面请求、按 capture/fusion/alarm 范围的刷新和表单操作状态 |
| `src/live.ts` | SSE 实时事件、按事件范围刷新、断线轮询和页面卸载清理 |
| `src/types.ts` | Server API 响应与请求关联数据类型 |
| `src/components/Chart.vue` | ECharts 生命周期和响应式尺寸管理 |
| `src/components/TrendChart.vue` | 单图、融合及区域人数趋势系列 |
| `src/components/HeatmapChart.vue` | 高对比密度热力图（连续插值位图）、相机安装点与虚线视锥、区域边线 |
| `src/components/CaptureImage.vue` | HTTP Blob 原图、SVG 检测框与 URL 释放 |
| `src/components/CalibrationPanel.vue` | 四点求解、完整矩阵录入及标定版本管理 |
| `src/style.css` | 高对比浅色主题、布局、表单及表格样式 |
| `vite.config.ts` | `base: './'` 与 `/api` 到 `127.0.0.1:8001` 的开发代理 |

## 开发步骤

以下命令从仓库根目录执行。首次开发时先确认 CrowdLens Server 已在本机 8001 端口运行。

**安装项目依赖。** 安装前端锁定依赖，并把 npm 缓存保留在本目录。

```bash
# 安装 Vue、Vite、TypeScript 与 ECharts 依赖
cd apps/studio
npm install --cache .npm-cache --registry=https://registry.npmmirror.com
```

**启动热更新开发服务器。** 保持终端运行，在浏览器打开 `http://localhost:5173/`。

```bash
# 启动 Studio 开发服务器和后端 API 代理
npm run dev
```

**检查类型并生成托管产物。** Server 从 `dist/` 服务 `/studio/` 页面。

```bash
# 校验 TypeScript 模板并打包生产资源
npm run build
```

## 实现约束

- 保持 Vue 3、Vite、TypeScript、ECharts、原生 `fetch` 和 CSS，不增加 UI 或 HTTP 请求框架。
- 页面按业务职责拆分。共享场景、会话和回放选择放在 `src/store.ts`，数据结构放在 `src/types.ts`。
- 仅读取或提交 `/api/v1` HTTP 接口。界面清楚显示加载、空数据和后端错误。
- 原图 URL、SSE、定时器及其他有生命周期资源须在组件或应用卸载时释放。
- 保留 `vite.config.ts` 的 `base: './'`，开发代理指向 `http://127.0.0.1:8001`。
- `node_modules/`、`.npm-cache/` 与 `dist/` 是依赖缓存或构建产物，不纳入源码交付。
- 修改后同步检查本文件和 `README.md` 是否仍符合实际页面、命令及接口实现。
