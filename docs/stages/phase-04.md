# Phase 4 — Vue 应用层（CrowdLens Studio）交付记录

更新时间：2026-12-23
状态：**已实现并通过构建、真实接口与无头浏览器交互验证**

## 1. 实施范围

将 `apps/studio/` 从 Phase 2.3 的轻量 Demo 升级为完整的 CrowdLens Studio（Vue 3 + Vite + TypeScript + ECharts，原生 `fetch` 与 CSS，无额外 UI/请求框架）：

- **布局与共享状态**：左侧七页导航、顶部场景/会话选择、服务状态与实时连接指示；共享场景、会话、回放批次/融合选择放在 `src/store.ts`；接口类型集中在 `src/types.ts`，请求封装 `src/api.ts`，取消请求与刷新协调 `src/query.ts`，SSE/轮询在 `src/live.ts`。
- **七个页面**：
  1. 总览 Overview：最新融合人数、最新批次、逻辑视角数、活跃告警数、批次总数、服务健康状态；最近批次人数趋势图；最新融合摘要；最新告警列表；最新采集图片缩略图与单图人数；
  2. 多视角监控 Camera Monitoring：会话/批次选择（默认优先多视角会话）、批次完整性、三视角原图 + SVG 检测框叠加 + 单图人数/模型/耗时/标定信息、重新检测、触发融合（支持强制重算与任务轮询）、批次最新融合摘要与跳转热力图；
  3. 场景与标定 Scene & Calibration：场景配置与新建、区域多边形编辑、网格分辨率与告警阈值；逻辑相机安装位置/姿态/FOV/可见区域编辑；标定版本列表、激活、说明更新；四点求解单应矩阵创建标定与完整 K/R/t 矩阵导入；
  4. 俯视热力图 BEV Heatmap：融合结果选择与指标卡（人数、批次、算法版本、有效视角、密度积分核对）；ECharts 密度网格（固定/可调色阶上限，单位人/m²，场景世界坐标米）；融合人员点、场景区域轮廓、相机可见区域与安装位置、精确单元格覆盖掩码（灰色代表无覆盖，不当作零密度）；区域统计表与融合说明；
  5. 历史分析 Historical Analytics：按会话过滤的批次趋势（融合人数与各相机单图人数、区域人数趋势）、汇总指标、批次回放表格，点击可跳转监控或热力图并携带批次；
  6. 告警管理 Alarm Management：场景阈值查看与保存、告警状态筛选与分页、级别/人数/阈值/消息/确认时间展示、确认操作与说明；
  7. 设备管理 Device Management：逻辑相机只读列表（安装位置/姿态/FOV/可见区域/当前有效标定）与标定版本详情、会话预期视角列表；明确不管理物理设备。
- **实时与生命周期**：`EventSource('/api/v1/events/stream')` 监听 `capture_received`、`fusion_created`、`alarm_created` 事件并防抖刷新当前页；断开时回退到 4 秒轮询；图片通过 Blob 加载，切换或卸载时取消请求并释放 Object URL；图表在卸载时销毁并释放 ResizeObserver。
- 构建配置：`vue-tsc --noEmit && vite build`，保持 `base: './'` 与开发代理 `/api -> http://127.0.0.1:8001`；构建产物 `dist/` 被 Server 挂载到 `/studio/`。

## 2. 文件清单

| 路径 | 职责 |
| --- | --- |
| `apps/studio/src/App.vue` | 七页导航、场景/会话选择、公共错误展示 |
| `apps/studio/src/store.ts` | 页面、场景、会话、回放批次与融合结果选择 |
| `apps/studio/src/api.ts`、`query.ts`、`live.ts`、`types.ts` | 请求封装、可取消查询/刷新、SSE/轮询、接口类型 |
| `apps/studio/src/pages/*.vue` | 七个业务页面 |
| `apps/studio/src/components/*.vue` | `Chart`、`TrendChart`、`HeatmapChart`、`CaptureImage`、`PhotoCard`、`BatchFusion`、`FusionSummary`、`SceneEditor`、`CameraEditor`、`CalibrationPanel`、`QueryState`、`Icon` |
| `apps/studio/src/style.css` | 高对比浅色主题、响应式布局、表单与表格 |
| `apps/studio/README.md`、`AGENTS.md` | 启动/构建步骤、页面与文件职责 |
| `apps/studio/package.json`、`vite.config.ts`、`tsconfig.json` | Vue 3 + Vite + TypeScript + ECharts 构建配置 |

## 3. 构建与验证结果

执行（2026-12-23，本地实测）：

```bash
# 类型检查并构建生产资源
cd apps/studio
npm run build
# 结果：vue-tsc --noEmit 通过，vite build 成功（约 2 s），
# 生成 dist/index.html 与按页面拆分的 JS/CSS 资源；
# 仅提示 ECharts Chart 分包超过 500 kB（压缩后约 200 kB），不影响功能。
```

浏览器与交互验证使用无头 Chrome（CDP）：

| 验证项 | 结果 |
| --- | --- |
| `/studio/` 托管加载 | 页面标题 `CrowdLens Studio`，顶部显示「实时连接」，无 Console 异常与页面错误 |
| 七个页面渲染 | 总览、多视角监控、场景与标定、俯视热力图、历史分析、告警管理、设备管理均正常加载真实接口数据，无 `.error` 提示 |
| 总览 | 最新融合 20 人、最新批次、逻辑视角 3、活跃告警 3、批次总数 12、服务正常；趋势图与告警列表正常 |
| 多视角监控 | 默认优先选择多视角会话 `SESSION_WILDTRACK`，展示 `BATCH_00001820` 三视角原图、检测框（11/13/14 人）、批次完整与融合摘要 20 人 |
| 俯视热力图 | ECharts 渲染密度网格、融合人员点 20 个、区域轮廓、相机可见区域、覆盖掩码（1132/1728 有效覆盖）、密度积分 20.000 人与融合人数一致、区域统计（西侧 4 人 / 东侧 16 人） |
| 历史分析 | 12 个批次汇总、10 个已融合批次、3 个告警批次、融合/单图人数趋势图与回放表格正常 |
| 告警管理 | 3 条告警（1 条严重、2 条警告），输入确认说明并确认后状态变为已确认，计数更新为待确认 2 / 已确认 1，无错误 |
| 设备管理 | 三个逻辑相机安装位置/姿态/FOV/可见区域/有效标定与两个会话预期视角正常展示 |
| 触发融合交互 | 多视角监控页点击「触发融合」后显示「已复用该批次的融合结果」，任务轮询正常 |
| SSE 实时连接 | 连接 `/api/v1/events/stream` 成功，页面左上显示实时连接；断开时 `live.ts` 回退到 4 秒查询 |

截图与验证产物保存在本地忽略目录 `apps/server/data/studio-*.png`（未提交 Git；包含真实人像画面，不得提交）。

## 4. 已知问题与限制

- 前端未做登录鉴权与权限控制，仅用于受控局域网演示；
- 实时更新依赖 Server SSE 与轮询回退，未做断线重连退避；Server 重启期间会显示错误提示；
- 历史趋势接口一次性返回最近 `limit` 个批次，未实现服务端分页；当前数据规模下正常；
- ECharts 按页面拆包，但 Chart 公共分包约 591 kB（gzip 约 200 kB），构建有体积提示；
- 场景与标定页的标定新建表单字段较多，四点标定使用单位内参/外参占位加 `homography_matrix`（融合时优先使用 `homography_matrix`），完整 K/R/t 导入仍可用；
- 真实手机 camera 模式上传的图片仍无标定（`calibration_id=null`），因此在 Studio 中只显示单图检测结果，不参与多视角融合。
