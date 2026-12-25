# CrowdLens 阶段状态与交付摘要（Phase 1–4）

更新时间：2026-12-25

CrowdLens 当前已完成阶段一至阶段四，形成从模拟/手机采集、正式上传存储、单图检测、多视角融合到 Vue 3 监控界面的完整链路；阶段五鲁棒性与阶段六最终报告尚未开始。

详细记录：

- `docs/stages/phase-01.md`（数据感知层）
- `docs/stages/phase-02-1.md`（数据库设计）
- `docs/stages/phase-02-2.md`（检测引擎）
- `docs/stages/phase-02-3.md`（存储与集成）
- `docs/stages/phase-03.md`（多视角融合与密度分析）
- `docs/stages/phase-04.md`（Vue Studio）
- `docs/api/server-api.md`（Server 业务接口）
- `docs/architecture/database-design.md`（数据库设计、ER 图、字段字典）
- `apps/server/README.md`、`apps/simulator/README.md`、`apps/edge/README.md`、`apps/studio/README.md`

## 当前状态

| 阶段 | 状态 | 说明 |
| --- | --- | --- |
| Phase 1 数据感知层 | **已交付** | Simulator 与 Android Edge 双模式采集、HTTP/MQTT 通信与测试接收端；Simulator 19 项测试通过 |
| Phase 2.1 Database Design | **已交付** | SQLite/SQLAlchemy/Alembic、七张核心表、真实 WILDTRACK 标定导入 |
| Phase 2.2 Detection Engine | **已交付** | 独立 YOLOv8n 检测包、18 项测试；密集场景微调权重已接入 Server |
| Phase 2.3 Storage & Integration | **已交付** | FastAPI 正式 Server、MinIO 原图存储、上传/查询/管理接口、自动单图检测与业务接口文档 |
| Phase 3 Multi-View Fusion | **已交付** | 独立融合算法包（27 项测试）、Server 融合/告警/趋势/SSE/MQTT 接口、WILDTRACK 实测验证 |
| Phase 4 Vue Application | **已交付** | Vue 3 + TypeScript + ECharts Studio 六个页面，热力图位于多视角监控下方，构建与无头浏览器验证通过 |
| Phase 5 / Phase 6 | **未开始** | 弱网鲁棒性、降级融合、故障注入、Redis 队列与最终报告待后续推进 |

## 关键验证摘要

- 自动化测试：Server 32 项、Simulator 19 项、Fusion Engine 27 项、Detection Engine 18 项通过；Studio `npm run build` 通过。
- 真实链路：Simulator → Android Edge → Server → MinIO/SQLite → 自动检测 → 多视角融合 → Studio，真实手机模拟模式上传验证通过；真实相机模式未标定照片仅做单图检测。
- WILDTRACK 融合（微调检测权重，conf 0.20，10 批次 30 张）：融合人数 MAE 3.2，位置精确率 0.8018、召回率 0.8549、平均定位误差 0.477 m，10/10 批次密度网格积分与融合人数一致；阈值 20 下产生 5 条告警。
- 前端：多视角监控自动跟随最新完整批次，按批次原子快照切换并仅刷新对应业务范围；热力图显示层连续插值位图，保持世界坐标方向与暖色色阶。

## 启动与复核

按照根目录 `README.md`（Windows 见 `README-windows.md`）的「首次准备」与「启动服务并查看结果」操作；接口文档与 Studio 地址为 `http://localhost:8001/docs`、`http://localhost:8001/studio/`。数据集、模型权重、本地数据库和本地虚拟环境不提交 Git。
