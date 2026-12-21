# CrowdLens Studio 模块说明（Phase 2.3 Demo）

本目录是 Phase 2.3 的轻量 Vue 演示界面，用于验证上传图片的检测框渲染与数据库写入记录展示；Phase 4 才会建设正式多模块 CrowdLens Studio。

## 文件职责

| 路径 | 职责 |
| --- | --- |
| `src/main.js` | 挂载 Vue 应用 |
| `src/App.vue` | 顶部标题、服务健康状态轮询与「检测画面 / 数据写入日志」两个页签 |
| `src/api.js` | 封装后端 REST 接口调用与统一错误信息解析 |
| `src/components/DetectionView.vue` | 轮询最新图片、加载原图与检测结果、SVG 叠加检测框、展示元数据与检测详情 |
| `src/components/InsertLogView.vue` | 轮询 `photo`、`detection_result` 与 `capture_batch` 接口并展示最近写入记录 |
| `src/style.css` | 高对比度浅色样式 |

## 约束

- 界面保持简单，只展示 Phase 2.3 已实现能力，不提前实现融合热力图等 Phase 3/4 功能。
- 通过 `/api/v1` 接口读取数据，不直接访问 SQLite/MinIO。
- 文字与背景对比度满足可读性要求（正文 ≥ 4.5:1）。
- 构建产物 `dist/` 会被 Server 挂载到 `/studio/`；`node_modules/`、`.npm-cache/`、`dist/` 均不提交 Git。
- 修改后同步更新 `README.md` 与本文件。
