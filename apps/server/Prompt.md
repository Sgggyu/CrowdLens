# CrowdLens Phase 2 — 分阶段开发任务与实施约束

> 历史任务文档：本文件记录 Phase 2 开发时的阶段划分与实施约束；其中逐小阶段人工 Review 流程已由项目负责人决定取消，Phase 2.1–2.3 与 Phase 3、Phase 4 均已完成，当前状态见根目录 `README.md` 与 `REVIEW.md`。

## 1. 项目背景

CrowdLens Phase 1 已完成，实现了 PC Simulator 与 Android Edge App 的图像采集、模拟数据回放、元数据封装及 HTTP 图像传输链路。

现在开始 Phase 2 开发。

本阶段的总体目标是完成数据库设计、独立人员检测引擎、正式后端服务、对象存储以及与第一阶段的端到端联调。

本阶段采用三个独立小阶段：

- Phase 2.1：Database Design
- Phase 2.2：Detection Engine
- Phase 2.3：Storage & Integration

每个小阶段原计划设置人工 Review Gate；项目负责人已决定不再逐小阶段人工 Review，三个阶段已连续完成。

## 2. 全局开发约束

### 2.1 开发前置要求

开始开发前：

1. 完整阅读项目根目录 `AGENTS.md`。
2. 阅读并遵守 `代码风格约束.md` 及仓库中其他工程约束。
3. 检查 Phase 1 实际代码、目录结构、依赖配置及测试记录。
4. 检查现有 `packages/contracts/capture.schema.json`、实际上传样例及响应契约。
5. 检查本地 WILDTRACK 数据集、C2/C5/C6 图像、标注及标定文件的实际目录。
6. 核对本文与现有 AGENTS.md 的冲突，将本文已确认的新决策同步至 AGENTS.md 的相应章节，保留其他未受影响的规划。

不得假设原有设计文档中的功能已经实现。以实际仓库代码、数据文件及测试结果为准。

### 2.2 技术栈

继续采用原 Python 后端技术路线：

- Python
- FastAPI
- Pydantic
- SQLite 3（正式数据库，2026-12-19 经项目负责人确认由 MySQL 8.4 LTS 调整；开启外键约束、WAL、busy_timeout）
- SQLAlchemy
- Alembic
- MinIO / MinIO Python SDK
- Redis / redis-py
- Docker Compose（后续 MinIO/Redis 等服务可选使用，不需为 SQLite 部署容器）
- Ultralytics YOLO
- OpenCV / NumPy
- pytest

数据库切换说明：2026-12-19 项目负责人确认组内与本机无 MySQL/Docker 环境，正式数据库改为 SQLite 3；原 MySQL/InnoDB、PyMySQL、MySQL Docker Compose 要求作废。Redis 为后续缓存、批次状态及异步任务服务，第 15 节独立学习 Demo 已由项目负责人确认跳过（不执行），不强制接入正式链路。

沿用原有 MQTT 规划，不将原始图片改为 MQTT 传输。

不引入 Java、Spring Boot、MyBatis 或 JNI 作为正式后端依赖。JNI、JDBC、MyBatis 如需学习，仅作为独立技术实验，不阻塞正式工程。

### 2.3 阶段隔离要求

禁止一次性实施三个小阶段。

收到本提示词后，仅允许执行 Phase 2.1。

每个小阶段完成后，必须：

- 输出实际完成的工作及文件清单。
- 输出关键设计决策及设计依据。
- 提供可独立复现的运行命令。
- 提供自动测试与实际运行结果。
- 提供项目负责人可以手动验证的 Review 指南。
- 说明未完成事项、已知问题及后续风险。
- 停止开发，等待项目负责人明确批准。

不得自行认定 Review 已通过，不得提前开始下一阶段。

### 2.4 业务范围

Server 只管理逻辑相机视角，不管理物理采集设备。

取消 device 表，不建设设备注册、物理设备绑定及设备管理模块。

取消 scene_region 表，不实现一个场景内部的多个业务区域。

场景是最小空间统计及告警单位。

一个场景配置一个人数告警阈值，可以产生多条历史告警记录。

保留独立采集会话与同步批次实体。

保存原始图片与单图检测结果，确保后续 Fusion Engine 可以直接复用检测结果，无须重复执行 YOLO 推理。

本阶段不实现空间融合、人员跨视角去重、密度热力图、正式告警系统、Vue 管理界面及复杂故障恢复。

---

# Phase 2.1 — Database Design

## 3. 阶段目标

完成数据库逻辑设计、物理设计、字段字典、表结构迁移及基础数据验证。

暂不实现 Detection Engine 与正式上传 API。

## 4. 数据库设计要求

完整项目保留以下十张候选业务表：

1. scene
2. camera
3. camera_calibration
4. capture_session
5. capture_batch
6. photo
7. detection_result
8. fusion_result
9. density_grid
10. alarm

Phase 2.1 仅实际建立前七张表。

fusion_result、density_grid 和 alarm 留待后续阶段。density_grid 是否独立持久化，根据第三阶段实际计算成本重新评估。

### 4.1 scene

管理独立物理监控场景。

核心字段：

- scene_id
- name
- description
- width_m
- height_m
- alarm_threshold
- created_at
- updated_at

明确世界坐标单位、场景原点和空间范围的表示约定，为后续标定与融合预留必要配置。

不建立 scene_region 表。

### 4.2 camera

管理逻辑相机视角。

核心字段：

- camera_id
- scene_id
- name
- enabled
- created_at
- updated_at

scene 与 camera 为一对多关系。

不得引入物理设备绑定字段或建立 device 表。

### 4.3 camera_calibration

管理逻辑相机的版本化标定参数。

核心字段：

- calibration_id
- camera_id
- version
- image_width
- image_height
- intrinsic_matrix
- distortion_coeffs
- rotation_matrix
- translation_vector
- homography_matrix
- is_active
- created_at

根据实际导入需要，允许补充最少量的标定来源、坐标单位、坐标系定义和预处理说明字段，说明新增字段的必要性。

camera 与 camera_calibration 为一对多关系。

联合唯一约束为 camera_id + version。

已经被历史图片引用的标定版本不得直接覆盖。

矩阵使用 JSON 等适当结构保存，不拆分为大量独立数值字段。

同一相机最多存在一个当前有效标定版本，必须明确该约束的实现方式。

### 4.4 WILDTRACK Calibration Importer

检查实际 WILDTRACK 数据集中的标定文件。

编写独立、可重复执行的标定导入脚本，支持 C2、C5、C6。

要求：

- 读取 intrinsic_zero 和 extrinsic 等实际标定文件。
- 正确建立数据集视角与 Phase 1 camera_id 的映射。
- 解析相机内参 K、旋转向量或旋转矩阵、平移向量。
- 必要时使用 OpenCV Rodrigues 完成旋转向量转换。
- 记录实际图像尺寸、坐标单位及畸变处理约定。
- 明确 WILDTRACK 原生世界坐标与 CrowdLens 米制坐标之间的转换关系。
- 与第一阶段现有 calibration_id 保持一致。
- 核对第一阶段 PNG 转 JPEG 过程中是否存在旋转、裁剪、缩放等影响标定的操作。
- 对参数矩阵维度、数值有限性、旋转矩阵合法性等进行基础校验。
- 导入重复数据时不得静默覆盖已有历史标定。

如果本地缺少真实标定文件，必须明确报告阻塞情况。

禁止使用伪造矩阵、单位矩阵或者随意填写的标定参数代替真实数据并宣称导入成功。

本阶段只完成标定导入与基础合法性验证，完整像素到世界地面投影验证留到 Phase 3。

### 4.5 capture_session

管理一次完整的采集任务。

核心字段：

- session_id
- scene_id
- name
- source
- expected_camera_ids
- capture_interval_ms
- status
- started_at
- ended_at
- created_at

expected_camera_ids 用于保存本次任务的预期逻辑视角集合。

明确会话创建机制与 Phase 1 上传协议之间的兼容关系。

不能为了建立会话表而强制修改 Android App。

如果现有协议没有提供完整的会话生命周期事件，则先使用服务端初始化配置或依据首个合法 CapturePacket 创建会话，明确哪些字段能够确定、哪些字段必须为空。

### 4.6 capture_batch

管理一次同步采集事件。

核心字段：

- session_id
- batch_id
- sequence
- expected_camera_ids
- scheduled_at
- status
- created_at
- completed_at

联合主键为 session_id + batch_id。

同一个 Session 包含多个 Batch，每个 Batch 包含多个逻辑相机视角的图片。

默认继承 Session 的预期视角集合，仅在批次有独立配置时保存覆盖值。

received_count、missing_count、同步时间偏差等低成本派生指标，原则上通过查询计算，不重复持久化。

当前阶段不实现复杂同步超时、迟到修订及重传恢复。

### 4.7 photo

保存原始图片元数据及 MinIO 对象引用。

核心字段：

- capture_id
- session_id
- batch_id
- camera_id
- calibration_id
- captured_at
- sent_at
- received_at
- source_frame_id
- source_timestamp
- width
- height
- format
- object_key
- size_bytes
- sha256
- schema_version

要求：

- capture_id 全局唯一。
- 使用 session_id + batch_id 建立联合外键。
- calibration_id 允许为空。
- 非空 calibration_id 必须对应图片所属 camera_id。
- camera 与 Session 必须属于相同场景。
- 同一批次每个逻辑视角只允许一张有效原始图片。
- 不保存 device_id，不建设物理设备管理。
- scene_id、source、sequence 优先从会话和批次获取，但必须先核对实际 CapturePacket 字段语义及一致性约束。
- 不丢失必要的采集时间、发送时间、接收时间及数据集来源信息。
- 不存储原始图片 BLOB、Base64 或长期保存预签名 URL。

保留 Phase 1 CapturePacket V1 原有字段及兼容性。协议中存在但不需要持久化的 device_id 可以完成协议校验后忽略。

### 4.8 detection_result

保存单张图片的人员检测结果。

核心字段：

- detection_id
- capture_id
- model_version
- config_hash
- inference_config
- boxes
- person_count
- inference_ms
- created_at

photo 与 detection_result 为一对多关系。

建立 capture_id + model_version + config_hash 联合唯一约束。

model_version 应能够追溯实际权重版本或权重文件哈希。

inference_config 保存实际推理参数，config_hash 应采用确定性的配置序列化方式生成。

boxes 使用 JSON 保存人体框 xyxy 坐标与置信度。

person_count 必须与 boxes 中有效人员检测框数量一致。

零人检测属于合法成功结果，应保存空数组及人数0。

检测失败不得伪装成零人检测结果。

不保存模型中间张量、绘制后的检测图片或可低成本计算的脚点坐标。

## 5. 数据库工程要求

- 使用 SQLite 3（正式数据库；原 MySQL InnoDB 已由 2026-12-19 决策替代）。
- 每个连接必须开启 `PRAGMA foreign_keys = ON`，使用 WAL 与 busy_timeout 缓解并发写锁。
- 时间统一采用 UTC；SQLite 无原生 DATETIME，统一使用 ISO-8601 毫秒级 UTC 文本（如 `2026-12-16T09:00:00.125Z`）保存并由应用层保证解析与格式一致。
- 明确主键、外键、非空约束、唯一约束、默认值与索引。
- 明确删除策略，默认保护历史数据和算法结果。
- 对场景、相机、采集时间、会话及批次等主要查询建立合理索引。
- 避免重复建立已由唯一索引覆盖的索引。
- 使用 SQLAlchemy 建立 ORM 模型。
- 使用 Alembic 实现版本化数据库迁移。
- 配置通过环境变量注入，不提交实际数据库密码。
- 编写测试数据初始化脚本。
- 验证真实 SQLite 数据库文件（开启外键约束），不得仅使用内存数据库或 Mock 替代正式数据库验收。

## 6. 独立学习 Demo

项目负责人缺乏实际后端开发经验，因此必须提供最小、独立、带解释的学习实验。

建议放在 labs 目录，具体位置遵守现有仓库规范。

本阶段需要：

### Demo A：sqlite3（原 PyMySQL Demo 随数据库切换调整）

使用 Python 标准库 sqlite3 演示数据库连接、建表、参数化 SQL、插入、查询、更新、事务提交、事务回滚及连接释放，并演示 `PRAGMA foreign_keys = ON`。

### Demo B：SQLAlchemy

使用同一简单业务表，对比原生 SQL、SQLAlchemy Core 与 ORM 的访问方式，解释 Engine、Session、连接池、对象映射和事务。

### Demo C：Alembic

演示初始化迁移环境、创建表结构、增加字段、升级及回滚迁移。

所有 Demo 均应具有 README、依赖安装命令、运行命令、预期输出及实际验证结果。

禁止将教学 Demo 与正式业务代码混杂。

## 7. Review Gate 1

完成以下交付物：

- 数据库设计文档及 ER 图。
- 完整字段字典。
- CapturePacket V1 字段到数据库字段的映射表。
- SQLite DDL。
- SQLAlchemy ORM 模型。
- Alembic migration。
- 数据库路径环境变量配置（无需 MySQL Docker Compose）。
- WILDTRACK 标定导入脚本及实际导入记录。
- sqlite3、SQLAlchemy、Alembic 独立学习 Demo。
- 自动测试与人工验证指南。

至少实际验证：

1. 七张核心表能够成功创建。
2. 场景与相机的一对多关系正确。
3. 相机与标定版本的一对多关系正确。
4. 不同 Session 可以使用相同 batch_id。
5. 非法场景、相机、批次或标定关联受到约束。
6. 同批次同视角的重复图片受到约束。
7. 一张图片可以对应多份不同模型或配置的检测结果。
8. 相同模型和配置的重复结果受到约束。
9. 标定文件真实导入，且能够查询其来源和版本。
10. 数据库迁移可在独立测试环境中复现。

输出 Review Gate 1 报告。

停止开发，等待项目负责人明确审核通过。

---

# Phase 2.2 — Detection Engine

仅在 Review Gate 1 通过后启动。

> 2026-12-19 项目负责人说明第二小阶段相对独立，要求与 Phase 2.1 一并实现；Phase 2.1–2.3、Phase 3、Phase 4 均已完成交付。

## 8. 阶段目标

实现独立、可复用、可测试的人员检测引擎。

Detection Engine 必须能够脱离 FastAPI、SQLite、MinIO、Redis、Android 和 MQTT 独立运行。

## 9. 模型选型

优先采用现有开源预训练模型，不从零训练。

以 YOLOv8n COCO person 检测模型作为首选基线。

如当前运行环境允许，可以增加 YOLOv8s 或其他轻量模型进行对比。

记录：

- 模型及权重来源。
- 软件包版本、权重版本与校验值。
- 模型许可及使用限制。
- 硬件与推理设备。
- 输入尺寸。
- confidence 阈值。
- NMS IoU 阈值。
- max_det 等影响密集人群检测的配置。

输出为人体检测框，不得将其错误命名为人头检测框。

不要求本阶段自行训练模型或修改神经网络结构。

## 10. 独立算法包

按照现有仓库结构建立 Detection Engine。

参考接口：

`DetectionEngine.detect(image, context) -> DetectionResult`

输入允许使用文件路径、图像数组或明确的图像数据类型。

输出至少包含：

- capture_id
- camera_id
- image_size
- boxes
- person_count
- model_version
- inference_config
- config_hash
- inference_ms

其中 boxes 保存原始图片像素坐标下的 xyxy 人体框及 confidence。

禁止将模型内部缩放尺寸下的坐标误作为原图坐标。

检测引擎与数据持久化解耦，不直接依赖数据库连接。

## 11. 识别性能与内存要求

- 模型权重只初始化一次，后续重复使用。
- 支持 CPU 推理。
- GPU 可用时允许配置启用。
- 默认不保存绘制后的检测图片。
- 提供独立可视化 Demo 供项目负责人 Review。
- 批量处理采用逐张读取、生成器或有界 Batch。
- 不一次性加载整个数据集的解码图像。
- 不长期保留模型输出张量和无用图像引用。
- 明确并发推理安全策略，避免无控制地为每个请求加载新模型。
- 记录冷启动耗时、稳定推理耗时及峰值内存。

## 12. WILDTRACK 检测实验

使用实际 C2、C5、C6 图片进行实验。

至少覆盖低密度、高密度、遮挡、远距离小目标等可获得的典型场景。

如果本地存在合法可用的逐视角标注：

- 正确处理不可见人员标注。
- 统计各视角真实人数。
- 比较模型检测人数和实际标注人数。
- 计算 MAE。
- 条件允许时计算 Precision、Recall 等检测指标。
- 记录漏检、误检及典型失败样本。

如果缺少标注，仅能报告推理结果和运行性能，不得虚构识别精度。

至少测试一组不同 confidence 阈值。

根据实测结果选择适合本项目的默认推理配置，说明模型精度、速度及资源消耗之间的取舍。

不要将最终系统的多视角融合精度要求直接等同于单图检测精度。

## 13. Review Gate 2

完成以下交付物：

- 独立 Detection Engine 算法包。
- 依赖与预训练权重使用说明。
- 单张图片检测 Demo。
- 多张图片批量检测 Demo。
- 检测框可视化示例。
- 标准化 DetectionResult JSON 示例。
- 模型精度与性能测试报告。
- 内存使用记录。
- 与 detection_result 表的字段映射说明。
- 自动化测试。

至少验证：

1. Detection Engine 可以脱离后端基础设施独立运行。
2. C2、C5、C6 图片可以正常执行推理。
3. 人体框坐标与原始图像尺寸一致。
4. 人数与有效检测框数量一致。
5. 零人图片正常返回空结果。
6. 非法图像产生明确错误。
7. 重复推理不重复初始化模型。
8. 批量推理不会无界积累图像和结果对象。
9. 输出可以无损转换为数据库需要的 JSON 结构。

输出 Review Gate 2 报告。

停止开发，等待项目负责人明确审核通过。

---

# Phase 2.3 — Storage & Integration

仅在 Review Gate 2 通过后启动。

## 14. 阶段目标

将 Phase 1 的采集传输能力、Phase 2.1 的数据库结构和 Phase 2.2 的人员检测引擎接入正式 CrowdLens Server。

实现原始图片和检测结果的持久化（SQLite + MinIO）。

## 15. 独立学习 Demo（已由项目负责人确认跳过，不执行）

> 2026-12-19 项目负责人确认本阶段不执行本节 MinIO、FastAPI、Redis 独立学习 Demo；以下内容仅保留作为原规划参考。

### Demo D：MinIO

- 使用 Docker Compose 启动 MinIO。
- 创建 Bucket。
- 上传、下载、查询、列举、删除对象。
- 理解 Object Key 和 Bucket。
- 生成具有有效期的预签名 URL。
- 验证上传下载前后的 SHA-256 一致。
- 重启容器后验证对象持久化。
- 演示文件对象及流式上传。
- 对比整文件读取与有界缓冲处理的内存特点。

核对实际使用的 MinIO Server 版本、镜像获取方式及许可，不盲目使用未经验证的 latest 标签。

### Demo E：FastAPI

- 实现普通 JSON 接口。
- 实现 multipart/form-data 接口。
- 使用 UploadFile 接收图片。
- 使用 Pydantic 或现有契约工具校验元数据。
- 演示异常响应和 OpenAPI 文档。
- 演示请求级数据库 Session 管理。

### Demo F：Redis

- 使用 Docker Compose 启动 Redis。
- 使用 redis-py 执行 SET、GET、DEL。
- 理解 TTL 与缓存过期。
- 演示最新场景人数缓存。
- 演示轻量任务 ID 的队列操作。
- 解释简单队列的任务丢失风险及后续可靠队列的必要性。
- 不在 Redis 中存储大量原始图像。

以上 Demo 必须独立于正式业务工程，并附带学习说明。

## 16. 正式后端工程

沿用 AGENTS.md 中既有目录和工程结构。

正式 Server 应具备清晰的职责划分：

- API Layer
- Application / Service Layer
- Database Repository
- Object Storage Repository
- Contracts / DTO
- Detection Engine Adapter
- Configuration
- Tests

不得为了本阶段开发将单体应用拆分为多个微服务。

## 17. 上传契约

继续使用 Phase 1 冻结的 CapturePacket V1。

正式接口：

`POST /api/v1/captures`

使用 HTTP multipart/form-data：

- image：原始 JPEG 二进制文件。
- metadata：CapturePacket V1 JSON。

禁止新增 Android App 必须提供的字段。

禁止重命名已有字段。

禁止为了后端表结构修改第一阶段的采集、元数据构造及上传逻辑。

Android App 原则上只需要修改接收端地址和上传路径。

服务端接收 device_id 时可以进行兼容性校验，但不需要将其持久化，也不得建立物理设备管理功能。

模拟模式保留 PC 下发的 calibration_id。

真实手机拍照且没有经过实际标定时，calibration_id 可以为空。

禁止将 WILDTRACK 标定直接套用到普通手机拍照图像上。

## 18. 原图存储策略

MinIO 使用私有 Bucket，Bucket 名称通过配置管理。

Object Key 沿用：

`raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg`

要求：

- 不将原图 BLOB 保存到 SQLite。
- 不使用 Base64 作为正式图片传输和存储方案。
- 不使用用户原始文件名作为唯一对象标识。
- 校验标识符，避免非法对象路径。
- 保存图片实际大小、尺寸、格式及 SHA-256。
- 使用 UploadFile、文件对象和有界缓冲。
- SHA-256 使用分块计算。
- 校验实际 JPEG 内容和尺寸。
- 设置合理的文件大小、图像像素数量及并发限制。
- 正确关闭临时文件与 MinIO HTTP 响应。
- 避免对已上传原始 JPEG 进行不必要的重复压缩。
- 不永久保存预签名访问 URL。

## 19. 持久化与检测流程

实现以下业务流程：

1. 接收图片和 CapturePacket V1。
2. 校验元数据与图像内容。
3. 校验逻辑相机、场景及标定引用。
4. 根据兼容性策略创建或查询采集会话和批次。
5. 计算文件大小及 SHA-256。
6. 将原图写入 MinIO。
7. 将原图元数据写入 SQLite。
8. 确认 MinIO 和 SQLite 均成功后，标记采集接收成功。
9. 调用 Detection Engine 执行单图检测。
10. 将检测框、人数、模型版本和推理配置写入 detection_result。
11. 更新或提供可查询的检测状态及批次完整性信息。
12. 释放本次处理过程中不再需要的资源。

原图接收成功与算法检测成功是不同的业务状态。

检测失败不得删除已成功持久化的原图。

本阶段采用最小、明确、可复现的检测触发方式。允许提供独立检测处理命令或接口，使其能够处理尚无检测结果的图片。

不要求提前建设完整 Redis 异步任务系统。

不得将未经持久化的内存后台任务作为可靠任务机制。

## 20. 一致性与异常处理

SQLite 与 MinIO 不共享事务。

本阶段实现最小的一致性保证：

- 不在原图与元数据尚未同时成功写入时返回接收成功。
- 对存储失败记录明确异常。
- 对可确认的数据库失败执行必要的对象补偿处理。
- 对无法确定事务结果的异常保留可追溯记录，不盲目删除可能已经被引用的对象。
- 对重复 capture_id 实现基本幂等校验。
- 相同 capture_id 但不同图片内容或关键元数据时，返回明确冲突。
- 同批次同视角出现不同 capture_id 时，按当前唯一性规则拒绝冲突。
- 重复运行相同模型和配置时，复用已有检测结果。
- 不将检测失败误认为检测到0人。

复杂崩溃恢复、补传、迟到修订及可靠任务调度留在 Phase 5 或对应后续阶段。

## 21. 查询接口

实现最小业务查询能力：

- 根据 capture_id 查询图片元数据。
- 根据场景、相机、会话和时间分页查询图片。
- 根据 capture_id 获取原图或受控访问 URL。
- 根据 session_id 查询同步批次。
- 根据 session_id + batch_id 查询同批次所有图片。
- 根据 capture_id 查询检测结果。
- 根据模型版本和推理配置筛选检测结果。
- 查询场景、逻辑相机及标定引用。

接口路径优先沿用现有 AGENTS.md 与第一阶段冻结契约。

不得创建未确认的大量管理后台 CRUD 接口。

## 22. Phase 1 联调

使用真实 Phase 1 Simulator 和 Android App 进行测试。

首先使用 WILDTRACK C2、C5、C6 三个视角。

至少发送10组同步批次，共30张图片。

验证：

- SQLite 中存在10个相应批次。
- photo 中存在30条有效图片记录。
- MinIO 中存在30个对应原图对象。
- 每个批次包含三个不同逻辑视角。
- 每张图像的数据库 SHA-256 与 MinIO 原始对象一致。
- 每张图片具有正确的会话、批次、视角及时间信息。
- 使用同一模型及推理配置执行检测后产生30条有效检测结果。
- 所有检测结果均可追溯到原始图片。
- 根据已有检测结果查询数据时，无须重新执行 YOLO。
- 同一张图片使用不同推理配置能够产生独立的检测结果。
- Server 和存储容器重启后，原始图片及数据库记录仍然可用。

额外使用真实手机拍照模式进行验证。

未标定真实拍照图像应能够正常上传及执行单图检测，且不会被错误赋予 WILDTRACK 标定。

真实 Android 联调不能以 Python 模拟请求或 Mock 测试代替。

如果当前环境无法访问真实手机，由项目负责人按照人工联调指南执行，Agent 必须将该验收项标记为待验证。

## 23. 性能测试

记录以下实测指标：

- HTTP 图片接收耗时。
- 图像校验与 SHA-256 耗时。
- MinIO 写入耗时。
- SQLite 写入耗时。
- YOLO 推理耗时。
- 检测结果写入耗时。
- 端到端总耗时。
- Python Server 峰值内存。
- MinIO 服务内存。
- 检测模型初始化内存。
- 持续处理多张图片时的内存变化趋势。

所有测试记录必须注明硬件环境、依赖版本、图片数量与分辨率。

不得使用理论估算代替实测结果。

不要求在缺少真实硬件数据的情况下保证固定性能指标。

## 24. Review Gate 3

交付：

- 正式 Python Server 工程。
- 完整 Docker Compose 配置。
- 数据库迁移与初始化脚本。
- MinIO 对象存储访问模块。
- Detection Engine 接入模块。
- MinIO、FastAPI、Redis 独立学习 Demo。
- OpenAPI 接口文档。
- 单元测试及集成测试。
- 30张图片的完整数据链路验证记录。
- 真实手机拍照验证记录。
- 性能与内存测试报告。
- 项目运行说明。
- 已知问题与 Phase 3 接入说明。

输出 Review Gate 3 报告。

停止开发，等待项目负责人审核。

---

# 25. 通用 Review 报告格式

每个小阶段完成后，使用以下结构输出：

## 实施范围

说明本阶段完成了什么，以及未实施哪些后续阶段功能。

## 文件清单

列出新增和修改的文件及职责。

## 核心设计

解释主要架构、接口、数据结构和实现决策。

## 学习指南

解释本阶段涉及的技术原理、最小示例及关键代码。

## 自动化测试结果

列出真实执行的命令、通过项、失败项和未执行项。

## 人工 Review 指南

提供项目负责人可直接运行的命令、检查位置和预期结果。

## 风险与限制

说明当前设计的已知不足、待确认事项及外部阻塞。

## 下一阶段建议

仅说明下一阶段的目标和依赖，不提前编写下一阶段代码。

## Review 状态

明确标记为 WAITING_FOR_REVIEW。

---

# 26. 当前立即执行的任务

现在只启动 Phase 2.1 — Database Design。

首先检查现有仓库、项目约束、CapturePacket V1、WILDTRACK 数据集及标定文件。

同步更新已经确认的 AGENTS.md 设计决策。

随后完成七张核心业务表的设计、数据库迁移、ORM 模型、标定导入及独立数据库学习 Demo。

完成实际验证并提交 Review Gate 1 报告后，立即停止开发。

未经项目负责人明确审核批准，不得启动 Phase 2.2 或 Phase 2.3。

Phase 2 全部完成并通过人工审核后，再正式进入 Phase 3 — Multi-View Fusion Engine。