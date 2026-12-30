# CampusMind 开发文档

> **对应竞赛规范**：覆盖 12 包零环应用体系结构、开发与构建环境、多端界面架构、软硬件要求、`/api/agent-workflows/*` 等高层模块与接口契约、共享数据样例、关键业务流转，以及无历史中性源码导出（`export_submission.py`）与 Android HTTPS 评审版构建机制。

---

## 1. 应用体系结构

CampusMind 采用**前后端分离 + 12 包零环 Java 业务网关 + 独立 FastAPI 微服务 + 双运行拓扑（便携单机 / 分布式容器）**的模块化架构：

```mermaid
flowchart LR
  subgraph Frontend["多端视图层"]
    UI["ui/ (Vue 3 + Pinia + Three.js)<br/>TodayCopilot / AgentWorkflowPanel / Chat"]
    TWIN["ui/twin/ (独立轻量数字孪生 ES Module)"]
    APK["android/ (原生 Java 客户端 v0.13)<br/>标准版 & HTTPS 评审版 APK"]
  end

  subgraph Backend["核心业务网关层 (12 包零环架构 · 122 个 Java 文件)"]
    WEB["campus.web: HTTP 控制器组合层<br/>AgentWorkflowController / CampusController 等"]
    DOM["领域包: agent / access / booking / schedule<br/>catalog / event / venue / study / community"]
    CORE["campus: 安全闭锁与兼容门面"]
    INF["campus.infra: JDBC / 缓存 / 运行时适配器<br/>(零向上业务依赖)"]
  end

  subgraph AIService["AI 与知识计算层 (ai-service/)"]
    FAST["app.py (FastAPI 异步网关 / 审计微批 / 内部守卫)"]
    PG["policy_snapshot.py & graph_index.py<br/>(50 份 SHA-256 验签规章 / V2 非挤出检索)"]
    OCR["image_extract.py & ocr.cjs<br/>(2 槽有界去 EXIF 离线双引擎 OCR)"]
    KNOW["knowledge.py / graph_rag.py / face.py<br/>(分句接地流式 RAG / 社区图谱 / 活体加密)"]
  end

  UI & TWIN & APK -->|"HTTPS / Gzip JSON & NDJSON Stream"| WEB --> DOM & CORE --> INF
  DOM -->|"内部令牌 + 有界连接外调用"| FAST --> PG & OCR & KNOW
```

### 1.1 `jdeps` 字节码级核验的 Java 12 包职责表

后端共 **`122` 个 Java 源文件**，划分为 **12 个显式职责包**（`45` 条包间依赖边）。由 `python -B lab/architecture_check.py --classes target/classes --report` 同时扫描源码与 `jdeps` 编译类文件，严格保证 **`0` 通配符导入、`0` `campus.infra` 向上反向依赖、`0` 未授权入边、`0` 循环强连通分量（SCC）**（详见 [architecture-boundaries-346.md](architecture-boundaries-346.md)）：

| 包名 | 架构层级与核心职责 | 代表类 |
| :--- | :--- | :--- |
| `campus.infra` | 最底层基础设施适配器：JDBC 连接与锁辅助、运行时配置、缓存与异步中继端口（无任何向上业务依赖） | `Jdbc`、`HttpSupport`、`RuntimeSettings`、`EventCache`、`RelayTasks` |
| `campus.access` | 身份会话解析、请求级鉴权缓存、角色委派与访问凭据模型 | `Identity` |
| `campus.agent` | 学生多工具事务工作流引擎：模型槽位抽取、确定性解析回退、纯函数业务/绩点策略、1–3 项复合批次与每日简报 | `AgentWorkflowService`、`AgentWorkflowPolicy`、`AgentWorkflowAiClient`、`AgentWorkflowUtteranceParser` |
| `campus.booking` | 活动选座、候补递补与事务外资格核验服务 | 选座与资格边界组件 |
| `campus.catalog` | 校区公开目录、分类与静态配置投影 | 目录查询组件 |
| `campus.community` | 校园社群、互助问答与协作讨论能力 | 社群协作组件 |
| `campus.event` | 活动生命周期、审核流转与席位状态领域逻辑 | 活动领域服务 |
| `campus.schedule` | 个人日程、排班核对、局部重排补丁与时间冲突检测 | 日程与冲突服务 |
| `campus.study` | 课程资料续读、互助学习室、求助诊断与分流契约 | 学习与求助分流服务 |
| `campus.venue` | 场馆元数据、实时热度口径与空间图谱映射 | 场馆空间服务 |
| `campus.web` | HTTP 控制器组合层：统一请求体大小/重复键校验、异常映射与路由暴露 | `AgentWorkflowController` 等控制器 |
| `campus` | 应用启动入口、Spring Security 默认闭锁、单次 Lua 令牌桶限流、6 类 `AgentActionCards` 契约与 `FaceDevice` 核验 | `CampusSecurity`、`AgentActionCards`、`FaceDevice`、`BookingController` |

### 1.2 仓库核心目录结构

| 目录 / 文件 | 职责说明 |
| :--- | :--- |
| `src/main/java/campus/` | Spring Boot `3.3.13` 核心后端（12 包零环分层，`122` 个 Java 源文件） |
| `src/main/resources/` | 应用配置（`application.properties`）、建表与迁移脚本、日志脱敏策略 |
| `src/main/webapp/assets/` | 静态配置、标准版 `2.29 MB` Draco 3D 模型（`campus-world-v3.glb`）及盲审版 `833 KB` 中性模型（`campus-world-neutral.glb`） |
| `ui/src/` | Web 前端主工程：`TodayCopilot.vue`、`AgentWorkflowPanel.vue`、`agentWorkflowRouting.ts`、`Chat.vue`、`Events.vue`、`GeoScene.ts`、`Knowledge.vue` |
| `ui/twin/` | 供公开总览与独立大屏复用的轻量级 3D/平面导览组件 |
| `ai-service/` | Python FastAPI 服务：分句接地流式 RAG、V2 `PolicyGraphIndex`、`policy_snapshot.py`（50 份验签规章）、`image_extract.py`（离线去 EXIF OCR）与活体加密人脸 |
| `android/` | 零重框架依赖的原生 Android v0.13 客户端源码、多 Profile 资产、标准版与 `--variant review` HTTPS 评审版构建脚本 |
| `campus-inference/` & `local-llm/` | 可选本地 GGUF CPU 推理适配服务（共享 `startLocalInferenceServer` 实现） |
| `competition/` | `SCORECARD.md`、`DEFENSE_QA.md`、`BUSINESS_VALUE.md`、无历史源码导出器（`export_submission.py`）、盲审扫描器、双节点/故障回执及 `daily-ai/` 评测集 |
| `lab/` | `architecture_check.py`、`audit344.py`、`docs326.py`、`competition_gate.py`、`demo-autoplay.cjs` 等工程门禁脚本 |

---

## 2. 开发与构建环境

| 组件 | 推荐开发版本 | 构建 / 验证入口 |
| :--- | :--- | :--- |
| **Java / 架构门禁** | JDK `17` 或 `21`（字节码目标 `17`），Maven `3.9+` | `mvnw.cmd -B package`、`python -B lab/architecture_check.py --classes target/classes --report` |
| **Node.js / 前端** | Node.js `22.x` 或 `24.x`，npm `10+`，Vite + `vue-tsc` + `esbuild` | `npm ci`、`npm run typecheck`、`npm run build` |
| **Python / AI 服务** | Python `3.11`–`3.13`，FastAPI，Pydantic v2，Pillow，Cryptography | `python -B -m unittest discover -s ai-service -p "test_*.py"` |
| **Android 标准与评审构建** | Android SDK Build-Tools `35.0.0` / API `34`（`CAMPUS_ANDROID_TOOLS`） | 标准包：`python -B android/build.py`；HTTPS 评审包：`python -B android/build.py --variant review --review-origin https://review.example.org`；门禁：`python -B lab/mobile_gate292.py`（远端 CI：`android-verification`） |
| **匿名源码与展示导出** | Python `3.11+`（零网络、零 Git 写入确定性导出） | `python -B competition/export_submission.py --verify`、`python -B competition/blind-review/check.py --repo` |
| **便携运行底座** | Apache Tomcat `10.1.34`（开启 Gzip）+ H2 `2.3.x` | 双击 `CampusMind-一键启动.cmd` / `CampusMind-一键停止.cmd`（按需检测本地验签活体模型，无模型/无摄像头静默回退标准登录） |
| **分布式与轻量容器底座** | Docker Compose v2（`tomcat:10.1.34-jdk21` 虚拟线程、Nginx、MySQL 8.4、Redis 7.4、RabbitMQ 4.1、Qdrant、Neo4j 5、FastAPI `uvloop`） | 全栈 18 服务：`compose.yaml`（总配额 `5,808 MiB`）；评委轻量 6 服务：`compose.demo.yaml`（总配额 `1,760 MiB < 2 GB`） |

---

## 3. 软硬件运行要求与容器资源预算

- **Web 浏览器**：Chrome / Edge `114+`、Firefox `115+` 或 Safari `16.4+`（支持 WebGL 2.0 时渲染 3D 校园，无 WebGL 自动降级至矢量平面图）。
- **Android 终端**：Android `8.0`（API 26）及以上（目标 SDK 34），支持离线快照阅读、本地 Tesseract4Android OCR、二维码扫描与飞行模式回退。
- **服务端最低/推荐配置**：
  - **便携单机模式（免 Docker）**：双核 4 线程 CPU、`4 GiB` 内存、`1.5 GiB` 磁盘；`CampusMind-一键启动.cmd` 仅在检测到本地验签活体模型目录或显式开关时启用人脸模块，无模型或无摄像头时静默回退标准登录不报错。
  - **评委 2 分钟轻量容器模式（`compose.demo.yaml`）**：双核 4 线程 CPU、`4 GiB` 宿主机内存即可运行（6 个核心服务配置上限合计 **`1,760 MiB`**，约 `1.76 GB < 2 GB`）。
  - **完整 18 服务容器集群（`compose.yaml`）**：推荐 4–8 核 CPU、`8 GiB` 及以上宿主机内存与 SSD 存储（17 个常驻容器配置上限合计由 **`18,828 MiB`（`18.83 GB`）** 压降至 **`5,808 MiB`（`5.81 GB` / `5.67 GiB`，直降 `69.15%`）**）。

### 3.1 全栈 18 服务资源配置预算表（`compose.yaml`）

> **口径区分说明**：下表数值均为 `compose.yaml` 声明的**容器内存硬上限配置预算（Configured `mem_limit` Cap）**，用于宿主机容量规划与防 OOM 隔离，**不等于、亦不冒充容器运行期实测 RSS 占用**（实测峰值由 `docker stats` 在具备 Docker 守护进程的目标主机独立采集）。

| 服务名 | 镜像 / 运行时基线 | 旧版上限 | 现版上限 | 缩减幅度 | 核心内存、并发与冷启动调优参数 |
| :--- | :--- | ---: | ---: | ---: | :--- |
| `web1` / `web2`（×2） | `campusmind-web:local`（`tomcat:10.1.34-jdk21`） | `2 × 768m` | **`2 × 448m`** | `-41.7%` | 共用镜像消除重复构建；开启 `spring.threads.virtual.enabled=true`；`MaxRAMPercentage=65.0`、`InitialRAMPercentage=40.0`、`+UseG1GC`、`MaxGCPauseMillis=100`；健康检查 `--interval=2s --start-period=15s` |
| `eligibility` | 复用 `campusmind-web:local`（RMI 独立进程） | `384m` | **`192m`** | `-50.0%` | 显式传入 `-XX:+UseSerialGC -Xms64m -Xmx128m` 并保留 3 项 RMI 超时；健康检查 `interval=2s` |
| `primary` / `replica`（×2） | `mysql:8.4`（GTID 主从） | `2 × 1024m` | **`2 × 448m`** | `-56.3%` | `--skip-performance-schema --mysqlx=OFF --innodb-buffer-pool-size=128M --innodb-log-buffer-size=8M --max-connections=80 --tmp-table-size=16M --max-heap-table-size=16M --table-open-cache=200`；`interval=2s` |
| `replica-init` | `mysql:8.4`（一次性主从引导作业） | 瞬态退出 | **瞬态退出** | — | `service_completed_successfully` 完成后即退出，不占常驻内存 |
| `graph` | `neo4j:5-community` | `1200m` | **`576m`** | `-52.0%` | `heap_initial=256m`、`heap_max=256m`、`pagecache_size=128m`、`transaction_total_max=128m` |
| `qdrant` | `qdrant/qdrant:v1.14.1`（`aistore` 内网） | `1500m` | **`384m`** | `-74.4%` | `QDRANT__STORAGE__ON_DISK_PAYLOAD=true`，`backends.py` 建集合启用 `vectors.on_disk=True` 与 `hnsw_config.on_disk=True` |
| `mq` | `rabbitmq:4.1.1-alpine` | `512m` | **`256m`** | `-50.0%` | `RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS="-rabbit vm_memory_high_watermark 0.6"`；`interval=2s` |
| `redis` | `redis:7.4-alpine` | `128m` | **`96m`** | `-25.0%` | `--maxmemory 64mb --maxmemory-policy noeviction --save "" --appendonly no`；`interval=1s` |
| `ai-service` | `campusmind-ai:local`（Python 3.11 Slim） | `5120m` | **`1024m`** | `-80.0%` | BuildKit pip 缓存挂载；`uvicorn --loop uvloop --http httptools`；BGE/重排/活体/TTS 严格按需懒加载，不阻塞 `/health`（`interval=2s`） |
| `ai-worker` | 复用 `campusmind-ai:local`（异步索引 Worker） | `5120m` | **`768m`** | `-85.0%` | 打破 `5g` 锚点继承；`CAMPUS_WORKER_ONLY=1` 与空密钥物理阻断人脸/重排模型加载 |
| `frontend` / `gateway` / `cache` | Nginx Unprivileged / Nginx 1.28 / Memcached | `96m / 128m / 96m` | **`48m / 64m / 64m`** | `-45.0%` | BuildKit `/root/.npm` 缓存挂载；非 root `101:101` 运行；Memcached `-m 32` |
| `nginx-exporter` / `prometheus` / `grafana` | 可观测性 Profile（`ops`） | `64m / 512m / 384m` | **`32m / 256m / 256m`** | `-43.3%` | Prometheus 追加 `--storage.tsdb.retention.time=24h` 控制时序块驻留内存 |
| **全栈 18 服务合计** | **17 个常驻容器 + 1 个一次性初始化作业** | **`18,828 MiB` (`18.83 GB`)** | **`5,808 MiB` (`5.81 GB`)** | **`-69.15%`** | **完整保留右起 CIDR、Lua 令牌桶、乐观锁、`aistore` 内网隔离、非 root 与 SHA-256 验签** |

### 3.2 评委 2 分钟开箱轻量编排（`compose.demo.yaml`，总预算 `1,760 MiB < 2 GB`）

针对评委笔记本裸机内存受限场景，提供独立 `compose.demo.yaml`（`gateway 64m` + `web 448m` + `eligibility 192m` + `ai-service 512m` + `primary 448m` + `redis 96m` = **`1,760 MiB`**），完整保留网关限流、RMI 事务外资格检查、Redis 分布式锁、50 份验签规章 Policy Guard、离线去 EXIF OCR 与便携知识库，并支持通过显式环境变量一键初始化匿名中性示范账号（`ops/demo-accounts-neutral.tsv`）：

```bash
python lab/create_env.py .private/demo.env
CAMPUS_DEMO_INIT=true CAMPUS_DEMO_PASSCODE="DemoReview#2026!" \
  docker compose --env-file .private/demo.env -f compose.demo.yaml up -d --build
```

---

## 4. 多端界面架构与核心视图说明

1. **首页 · 今日副驾驶（`/#/home` -> `TodayCopilot.vue`）**：四象限卡片展示「今日空档推荐」「排期冲突提醒」「待确认席位」「知识库续读」及端云隐私路由徽标。
2. **受控对话、每日简报与多工具工作流台（`/#/chat` -> `Chat.vue` + `AgentWorkflowPanel.vue` + `ChatItineraryPanel.vue` + `ChatRescuePanel.vue`）**：
   - 顶部呈现**每日简报行动卡（Daily Briefing）**，最多展示 3 张本人未来 24 小时待办、未确认批次或跟进提醒；
   - 输入区支持**自然语言一句话代办**、**通知截图上传转草稿**与**证明图片纯文本只读核对**，由 `agentWorkflowRouting.ts` 自动分流普通规章问答与事务草稿；
   - `AgentWorkflowPanel.vue` 展示结构化槽位摘要、Policy Guard 规章条款卡片与证明材料提示、工具调用轨迹、「3D 路线」直达按钮、1–3 项复合批次复选框（支持部分确认）及一键撤回按钮。
3. **活动中心与电子票夹（`/#/events` -> `Events.vue`）**：承载多维无冲突筛选、月历票夹、递补确认、二维码电子票导出及社团/管理/核验端工作台。
4. **3D 数字孪生校园地图（`/#/map?view=3d` -> `CampusMap.vue` + `GeoScene.ts`）**：支持 6 大预设机位、`VenuePick_*` 建筑点击聚焦、实时余位简报卡、A* 步行发光管线巡览与昼夜光影切换。
5. **我的隐私知识库（`/#/knowledge` -> `Knowledge.vue`）**与**现场协作大屏（`/#/screen`）**：提供双隔离区资料管理、分布式回收站恢复与 WebSocket 实时签到态势展示。

---

## 5. 高层模块职责与 `/api/agent-workflows/*` 接口契约

### 5.1 学生多工具事务工作流 REST 契约（`AgentWorkflowController.java`）

所有 `/api/agent-workflows/**` 端点强制校验：**当前会话必须为本人 `student` 角色、`scope == ""`、`uid == effective` 且未携带 `X-Campus-Grant` 委派头**（违者一律返回 `403 AGENT_WORKFLOW_REJECTED`）；JSON 请求体限制 `<= 64 KiB` 并启用 `FAIL_ON_READING_DUP_TREE_KEY` 与 `FAIL_ON_TRAILING_TOKENS`；图片请求体限制 `<= 5 MiB` 且仅接受 `image/png`、`image/jpeg`、`image/webp`：

完整请求、响应、枚举、版本约束与错误模型见[机器可读 OpenAPI 3.1 契约](openapi/agent-workflows.yaml)。它不是独立维护的手抄清单：`lab/test_openapi_contract.py` 会从控制器解析实际方法与路径，并核对所有本地 `$ref`、鉴权声明和关键 fail-closed 边界。

| HTTP 方法与路径 | 功能说明 | 关键输入与并发/安全约束 |
| :--- | :--- | :--- |
| `GET /api/agent-workflows` | 查询本人工作流列表 | 只读返回本人历史草稿、已确认及已撤回记录，标记 `confirmationRequired=true` |
| `POST /api/agent-workflows` | 结构化草稿预览 | 按 `kind`（`leave`/`space`/`eligibility`/`todo`/`repair`）校验槽位并附带 Policy Guard 条款，仅生成 `draft`，零业务落库副作用 |
| `GET /api/agent-workflows/daily-briefing` | 今日校园副驾驶简报卡 | 只读聚合本人未来 24 小时待办、未确认批次与跟进提醒，确定性排序且最多返回 3 张 |
| `POST /api/agent-workflows/parse` | 自然语言一句话解析 | 仅接受单字段 `{"utterance": "..."}`（2–300 字）；连接外模型抽取 + 原句接地 + 策略复核，生成单笔或 1–3 项复合批次草稿或 `needs_clarification` |
| `POST /api/agent-workflows/parse-image` | 通知截图转工作流草稿 | 内部 2 槽有界去 EXIF 离线 OCR 提取文本后进入受控解析，预览不自动创建正式待办 |
| `POST /api/agent-workflows/proof-text` | 证明材料只读 OCR 核对 | 仅返回离线去 EXIF 识别纯文本供前端核对与清除，**不创建工作流、不写数据库、不当作审批结论** |
| `GET /api/agent-workflows/items/{id}` | 单笔工作流详情回读 | 校验 UUID 格式与本人 `owner_uid` 归属 |
| `GET /api/agent-workflows/batches/{batchId}` | 复合批次及子项状态回读 | 返回父批次 `state`、`revision` 及 1–3 个有序子工作流快照 |
| `POST /api/agent-workflows/batches/{batchId}/confirm` | 复合批次全部或部分确认 | 仅接受 `expectedRevision` 与可选 `selectedIds`（1–3 项）；父子双锁核验，部分勾选返回 `partially_submitted` 并递增版本，并发冲突返回 `409` |
| `POST /api/agent-workflows/confirm` | 单笔草稿正式确认 | 仅接受 `id` 与 `expectedRevision`；在数据库锁内重查空间冲突并创建关联提醒或时段占用 |
| `POST /api/agent-workflows/undo` | 已确认工作流可逆撤回 | 仅接受 `id` 与 `expectedRevision`；仅释放该工作流创建的提醒或空间时段并推进状态为 `undone` |

`POST /api/agent-workflows/parse` 对**单动作、高置信的个人待办与报修跟进**启用本地快路径：确定性解析已成为可执行草稿时直接返回；能够确定办理类型但缺少必填槽位时，也在本地立即返回明确追问，不发起云端请求。复合句、制度咨询、越权文本以及请假、空间预约、资格核算仍保留模型优先与确定性校验链路。单个时钟时间不会自动补造成时间窗，提醒和报修仍须由用户补充结束时间，保持冻结消融集的 fail-closed 口径。

### 5.2 短事务选座与请求幂等防重（`BookingController.java`、`ui/src/http.ts`）
- 前端 `http.ts` 使用 `WeakMap(Blob/FormData)` 对象身份指纹拦截连点重复写请求，同时放行同尺寸不同文件的并发上传；
- 后端选座在事务外完成身份缓存解析与外部资格检查，再进入 `READ_COMMITTED` 短事务扣减席位。

---

## 6. 共享数据模型与标准接口样例

### 6.1 核心关系表结构摘要
- `identities` / `login_sessions`（仅存 SHA-256 令牌摘要） / `role_grants` / `passkey_credentials`：认证与最小权限委派。
- `events` / `tickets` / `event_reviews` / `personal_plans`：含乐观锁 `revision` 的活动席位与个人行程快照。
- `agent_workflow` / `agent_workflow_batch`：多工具事务工作流主表（含 `id`、`owner_uid`、`kind`、`state`、`revision`、`venue`、`starts_at`、`ends_at`、`task_id`、`batch_id`、`batch_index`）与复合批次乐观锁父表。
- `chat_threads` / `chat_turns` / `audit_logs`：多轮对话与不可篡改审计日志。

### 6.2 复合工作流批次部分确认 JSON 契约样例

```json
{
  "request": {
    "expectedRevision": 1,
    "selectedIds": ["5f2c8b10-6e11-4d9a-9b2a-1c3d5e7f9a01"]
  },
  "response": {
    "batchId": "9a1d4e20-3b12-4c8e-8a10-2b4c6d8e0f12",
    "state": "partially_submitted",
    "revision": 2,
    "confirmationRequired": true,
    "items": [
      {
        "id": "5f2c8b10-6e11-4d9a-9b2a-1c3d5e7f9a01",
        "kind": "space",
        "state": "confirmed",
        "venuePick": "VenuePick_LibraryEast",
        "routeUrl": "/map?view=3d&dest=LibraryEast"
      },
      {
        "id": "7b4e9c30-8f22-4a1b-9c3d-4e5f6a7b8c02",
        "kind": "todo",
        "state": "draft"
      }
    ]
  }
}
```

### 6.3 受控 Action Card 与分句接地流式协议（NDJSON）样例

```json
{"type": "status", "data": "正在检索当前知识域"}
{"type": "delta", "data": "示范体育馆工作日开放时间为 08:00 至 22:00 [1]。"}
{"type": "done", "data": {"answer": "示范体育馆工作日开放时间为 08:00 至 22:00 [1]。", "abstained": false, "sources": [{"ref": 1, "chunk": "c1", "heading": "场馆开放细则", "location": "第 2 页", "version": 1}]}}
```

---

## 7. 关键业务数据流转时序

1. **一句话/截图复合代办与 3D 联动**：学生在 `/#/chat` 输入复合诉求或上传通知截图 $\to$（若为图片先经 `/parse-image` 2 槽离线去 EXIF OCR 回显核对）$\to$ `/parse` 在连接外抽取槽位、原句接地并查询 Policy Guard 50 份验签规章 $\to$ 生成含 `VenuePick_*` 链接的复合批次草稿 $\to$ 学生一键跳转 `/map?view=3d` 预览 A* 步行路线 $\to$ 返回面板勾选 1 项先行确认（`partially_submitted`，`revision=2`）或全量确认，必要时点击撤回释放本地占用。
2. **副驾驶发现与跨端离线接续**：Web 端拉取 Gzip 压缩 `/api/state` 并结合本机日历求解无冲突推荐 $\to$ 二次确认选座写入短事务并经 WebSocket `/live` 刷新现场大屏 $\to$ Android v0.13 客户端通过 `ReentrantReadWriteLock` 并发同步最新票夹至本地离线快照，在地下室或飞行模式下仍可脱机亮码核验。

---

## 8. 无历史中性源码快照、Android HTTPS 评审包与盲审隔离机制

1. **双端多 Profile 展示解耦**：Web（`campus-profile.json`）与 Android（`android/assets/profiles/blind-review.json`）共用同一套切换协议，`?profile=blind-review` 即可切换为中性示范场馆文案。
2. **确定性无历史源码导出器（`competition/export_submission.py`）**：
   - 运行 `python -B competition/export_submission.py --zip`，生成 `outputs/blind-submission/` 与同名 ZIP。也可以用 `--out` 指定一个尚不存在的仓外绝对目录。导出过程不访问网络，不改动 Git 历史或已有交付件。
   - 在安装依赖前运行 `python -B competition/export_submission.py --verify --zip` 复核整个交付件。扫描器逐文件核对文本和已审阅资源，反向检查文件名及原始字节中的仓库标识、旧目录、开发路径和真实底图引用。任意命中都会中止导出。
   - 将 ZIP 解压到独立目录，在该目录依次执行 `npm ci --ignore-scripts --no-audit --no-fund`、`npm run typecheck`、`npm run build`。依赖和编译产物只写入解压副本。
   - 自动清洗开发期批次号类名/文件名、锁定 Web 与 Android 默认 `blind-review` 模式、禁用外部地图服务跳转、交叉核验全部前端与 Android `/api/*` 及 `/compat/*` 路由均存在对应的后端 `@RestController` 映射；
   - 随包绑定经结构与 SHA-256 双重校验的 **`833,556 B`（约 `833 KB`）中性三维场景 `campus-world-neutral.glb`**（6 个 `VenuePick_*` 根节点与合成路网坐标精确一致，配 5 张 `256×256` 无 EXIF WebP 贴图）并输出整包 `SHA256.txt`。
3. **Android HTTPS 专属评审构建与 CI API 34 实测（`android-verification`）**：
   - `python -B android/build.py --variant review --review-origin https://<domain>` 会生成独立包名 `app.campusmind.mobile.review`，强制覆盖网络安全配置为 `cleartextTrafficPermitted="false"`（严禁一切明文 HTTP），并固化 `blind-review` Profile；
   - GitHub Actions 工作流 `.github/workflows/android.yml`（`android-verification`）每次自动编译标准版与评审版 APK、校验 `apksigner` 签名配对，并启动干净的 **Android API 34 x86_64 模拟器**完成冷启动、飞行模式离线登录重试以及 `320dp`/`390dp` 2.0 倍大字号软键盘无遮挡插桩巡检。
