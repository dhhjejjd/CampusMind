# CampusMind 开发文档

> **对应竞赛规范**：覆盖应用体系结构、开发与构建环境、多端界面架构、软硬件要求、高层模块设计、共享数据样例、关键业务流转及多端匿名展示机制。

---

## 1. 应用体系结构

CampusMind 采用**前后端分离 + 独立 AI 微服务 + 双运行拓扑（便携单机 / 分布式容器）**的模块化架构：

```mermaid
flowchart LR
  subgraph Frontend["多端视图层"]
    UI["ui/ (Vue 3 + Pinia + Element Plus + Three.js)"]
    TWIN["ui/twin/ (独立轻量数字孪生 ES Module)"]
    APK["android/ (原生 Java Android 客户端 v0.13)"]
  end

  subgraph Backend["核心业务网关层 (src/main/java/campus)"]
    SEC["CampusSecurity / ApiFilter / Identity"]
    CTRL["CampusController / BookingController / AiController / PasskeyController"]
    DOM["StudentChat / AgentActionCards / RehearsalSolver / PersonalPlan / FaceDevice"]
  end

  subgraph AIService["AI 与知识计算层 (ai-service/)"]
    FAST["app.py (FastAPI 异步网关 / 审计微批 / 内部守卫)"]
    KNOW["knowledge.py (混合检索 / 分句增量接地校验)"]
    GRAPH["graph_rag.py (三元组抽取 / 实体归一化 / 社区摘要)"]
    STORE["store.py & portable.py (Qdrant + Neo4j / SQLite WAL)"]
  end

  UI & TWIN & APK -->|"HTTPS / Gzip JSON & NDJSON Stream"| SEC --> CTRL --> DOM
  CTRL -->|"内部令牌 + 多跳身份核验"| FAST --> KNOW & GRAPH --> STORE
```

### 仓库核心目录结构

| 目录 / 文件 | 职责说明 |
| :--- | :--- |
| `src/main/java/campus/` | Spring Boot 3.3 核心后端（7 包分层：`campus` 核心安全/Agent 契约 + `web` / `infra` / `event` / `venue` / `study` / `community` 六大领域子包） |
| `src/main/resources/` | 应用配置（`application.properties`）、建表与轮次脚本、日志脱敏策略 |
| `src/main/webapp/assets/` | 静态配置（`campus-config.json`、`campus-profile.json`、`campus-geo.json`、`campus-landmarks.json`）与 `2.29 MB` Draco 3D 模型 |
| `ui/src/` | Web 前端主工程：今日副驾驶、模块化对话助手（`Chat.vue` + 子面板）、活动中心、3D 地图（`GeoScene.ts`）、隐私知识库 |
| `ui/twin/` | 供公开总览与独立大屏复用的轻量级 3D/平面导览组件 |
| `ai-service/` | Python FastAPI 服务：多格式文档解析、分句接地流式 RAG、GraphRAG、活体检测与 AES-256-GCM 向量存储 |
| `android/` | 零第三方重框架依赖的原生 Android 客户端源码、展示 Profile 资产、离线签名构建与 JVM 契约测试 |
| `campus-inference/` & `local-llm/` | 可选本地 GGUF CPU 推理适配服务（共享 `startLocalInferenceServer` 核心实现） |
| `competition/` | 评委成绩单、商业价值证据包、盲审全仓扫描器（`blind-review/check.py`）、中性资产导出器与自动化评测脚本 |
| `docs/` | 项目计划书、四大官方工程报告、本地部署指南与 `docs/fixes/` 历史缺陷追溯索引 |

---

## 2. 开发与构建环境

| 组件 | 推荐开发版本 | 构建 / 验证入口 |
| :--- | :--- | :--- |
| **Java / Maven** | JDK `17` 或 `21`（字节码目标 `17`），Maven `3.9+` | `.runtime/apache-maven-3.10.3/bin/mvn.cmd -o -B package` |
| **Node.js / 前端** | Node.js `22.x` 或 `24.x`，npm `10+`，Vite + `vue-tsc` + `esbuild` | `npm ci`、`npm run typecheck`、`npm run build` |
| **Python / AI 服务** | Python `3.11`–`3.13`，FastAPI，Pydantic v2，Cryptography | `.runtime/library-env/Scripts/python.exe -B -m unittest discover -s ai-service -p "test_*.py"` |
| **Android 工具链** | Android SDK Build-Tools / Platform（通过 `CAMPUS_ANDROID_TOOLS` 指定） | `python android/build.py`、`python -B lab/mobile_gate292.py` |
| **3D 资产管线** | Blender `5.3+`（Draco 网格导出）+ Three.js `DRACOLoader` | `src/main/webapp/assets/campus-world-v3.glb` |
| **便携运行底座** | Apache Tomcat `10.1.34`（开启 Gzip）+ H2 `2.3.x` | 双击 `CampusMind-一键启动.cmd` / `CampusMind-一键停止.cmd` |
| **分布式容器底座** | Docker Compose v2（Nginx、MySQL 8 主从、Redis 7、RabbitMQ、Qdrant、Neo4j） | `compose.yaml` + `nginx.conf` |

---

## 3. 软硬件运行要求

### 3.1 客户端环境
- **Web 桌面/移动浏览器**：Chrome / Edge `114+`、Firefox `115+` 或 Safari `16.4+`（开启 WebGL 2.0 时渲染完整 3D 校园；无 WebGL 环境自动降级至矢量平面导览图）。
- **Android 终端**：Android `8.0`（API 26）及以上，支持离线快照阅读、相机二维码/海报扫描与权限动态回退。

### 3.2 服务端环境
- **便携单机演示最低配置**：双核 4 线程 CPU、`4 GiB` 可用内存、`1.5 GiB` 磁盘空间（无需独立显卡或 Docker）。
- **完整容器集群推荐配置**：8 核 CPU、`16 GiB` 内存、SSD 存储（承载双 Web 节点、MySQL 主从、Redis、Qdrant、Neo4j 与 FastAPI 服务）。

---

## 4. 多端界面架构与核心视图说明

1. **首页 · 今日副驾驶（`/#/home` -> `TodayCopilot.vue`）**：面向学生角色的首屏工作台，采用响应式四卡片网格展示「今日空档推荐」「排期冲突提醒」「待确认席位」「知识库续读」，并提供隐私路由状态徽标（`InferenceBadge.vue`）。
2. **受控对话与行程规划台（`/#/chat` -> `Chat.vue` + `ChatItineraryPanel.vue` + `ChatRescuePanel.vue`）**：
   - 顶部支持切换「问校园 / 查文档 / 找关联 / 归纳主题 / 综合问答 / 知识图谱」；
   - 消息流内置结构化 `ActionCards`、活动事实核对条、待确认报名回执与「3D 路线」直达按钮；
   - 右侧/底部集成「小知的推荐偏好」抽屉（含一键暂停个性化与夜间免打扰）、「历史对话」检索抽屉、「本机日历空闲核对」弹窗及内置语音朗读控制条。
3. **活动中心与电子票夹（`/#/events` -> `Events.vue`）**：统一承载学生端封面/列表发现、多维无冲突筛选、月历票夹、递补确认、二维码电子票海报导出，以及社团端送审、管理端审批与签到员核验面板。
4. **3D 数字孪生校园地图（`/#/map?view=3d` -> `CampusMap.vue` + `GeoScene.ts`）**：支持 6 大预设机位胶囊栏、`WASD` 街道漫游、双击飞入、建筑实体点击聚焦、毛玻璃场馆实时余位简报卡、A* 步行发光管线巡览与昼夜光影切换。
5. **我的隐私知识库（`/#/knowledge` -> `Knowledge.vue`）**：划分「个人资料」与「示例资料」双隔离区，支持拖拽批量上传、离线笔记队列自动补传、三版本历史回溯、分布式回收站恢复与原文在线预览。
6. **现场实时协作大屏（`/#/screen` & `/display.html`）**：WebSocket 驱动的全校/分场馆实时签到趋势、候补排行与断网指数退避自愈提示。

---

## 5. 高层模块职责与接口契约设计

### 5.1 认证与权限边界（`CampusSecurity.java`、`Identity.java`）
- 会话凭证采用高熵随机 Bearer Token，服务端仅在 `login_sessions` 表存储 SHA-256 摘要（`Identity.sha`），绝不落盘明文令牌。
- 支持细粒度角色授权委派（`X-Campus-Grant` 头对应 `role_grants` 表中的 `role_name` 与 `scope_id`），委派状态下自动禁止修改本人私有行程或长期记忆。

### 5.2 短事务选座与幂等防重（`BookingController.java`、`ui/src/http.ts`）
- **前端防重**：`http.ts` 对在途写请求按 `method + url + params + WeakMap(Blob/FormData)/JSON` 计算精确请求指纹，拦截连点重复提交，同时允许并发上传同字节大小的不同文件。
- **后端事务隔离**：先在事务外执行 `Identity.identify` 与 `EligibilityCheck`，通过后进入 `READ_COMMITTED` 短事务锁定对应活动行，校验余位、报名窗口与时间冲突后写入票据与审计日志。

---

## 6. 共享数据模型与标准接口样例

### 6.1 核心关系表结构摘要（`init.sql`）
- `identities` / `login_sessions` / `role_grants` / `passkey_credentials`：多模态认证与最小权限委派。
- `events` / `tickets` / `event_reviews` / `personal_plans`：含乐观锁版本号 `revision` 的活动生命周期、席位状态机（`booked` / `waiting` / `offered` / `in` / `cancelled`）与个人行程快照。
- `chat_threads` / `chat_turns` / `audit_logs`：按用户隔离的多轮对话历史、待确认报名预览与不可篡改操作审计。

### 6.2 受控 Action Card 共享 JSON 契约样例

```json
{
  "reply": "已为你核对今晚无冲突场次，推荐参加「晚间摄影交流」。报名需你本人确认：",
  "nextAction": {
    "type": "openRecommendations",
    "label": "查看推荐依据",
    "requiresConfirmation": false
  },
  "actionCards": [
    {
      "id": "rec-42",
      "kind": "recommendation",
      "title": "晚间摄影交流",
      "summary": "图书馆东馆 · 余位 12 席 · 与已确认行程无冲突",
      "requiresConfirmation": true,
      "actions": [
        {
          "type": "reviewBooking",
          "label": "预览并核对报名",
          "target": "event:42",
          "requiresConfirmation": true
        },
        {
          "type": "openEvent",
          "label": "查看活动详情",
          "target": "/events?id=42",
          "requiresConfirmation": false
        }
      ]
    }
  ]
}
```

### 6.3 知识库分句接地流式协议（NDJSON）样例

```json
{"type": "status", "data": "正在检索当前知识域"}
{"type": "delta", "data": "体育馆工作日开放时间为 08:00 至 22:00"}
{"type": "delta", "data": " [1]。"}
{"type": "delta", "data": "周末团体借用场地需提前在线提交预约申请 [1]。"}
{"type": "done", "data": {"answer": "体育馆工作日开放时间为 08:00 至 22:00 [1]。周末团体借用场地需提前在线提交预约申请 [1]。", "abstained": false, "sources": [{"ref": 1, "chunk": "c1", "heading": "场馆开放细则", "location": "第 2 页", "version": 1, "text": "体育馆工作日开放时间为八点到二十二点，周末需要提前预约场地。"}]}}
```

---

## 7. 关键业务数据流转时序

以**「学生在对话助手发现活动 -> 一键查看 3D 步行路线 -> 预览并确认报名 -> 手机端离线查看票夹」**为例：

1. **状态同步**：Web 端登录后拉取 `/api/state`（Gzip 压缩 JSON），Pinia `store.ts` 同步服务器基准时钟 `synced`、活动列表 `events` 与个人票夹 `tickets`，并缓存脱敏端侧快照至本机存储。
2. **副驾驶查询与路网联算**：用户在首页或对话页触发排程，前端加载 `/assets/campus-geo.json` 构建路网图，结合 `/compat/shifts` 排班与本机日历空闲时段计算出无冲突候选方案；若勾选云端授权则由后端协同解析复杂自然语言条件。
3. **3D 数字孪生导航**：点击候选活动「3D 路线」，路由跳转至 `/#/map?view=3d&from=...&dest=...&tour=1`，`GeoScene.ts` 按需加载 `campus-world-v3.glb` 与 Draco WASM 解码器，绘制发光路径并驱动相机沿曲线巡览。
4. **二次确认选座**：点击「预览报名」仅在当前会话生成 `pending` 预览卡（不扣减正式席位）；用户点击「确认报名」后调用 `/api/chatJoin`，后端在事务外完成资格核验、短事务内扣减余位并通过 WebSocket `/live` 广播刷新大屏与多端票夹。
5. **Android 端跨端接续**：Android 客户端通过 `ReentrantReadWriteLock` 并发拉取最新票夹并写入本地离线缓存；即使进入地下室或断网环境，仍可离线展示已确认场次与电子签到码。

---

## 8. 多端展示与匿名盲审隔离机制

为彻底杜绝竞赛评审中的校方身份泄露，系统从架构层实现了**展示配置与业务内核解耦**：
- Web 端（`src/main/webapp/assets/campus-profile.json`）与 Android 端（`android/assets/profiles/blind-review.json`）共用同一套多 Profile 切换协议；追加 `?profile=blind-review` 即可将校区与 6 大核心场馆统一切换为“示范校园 / 示范体育馆 / 示范学习中心”中性文案，且自动隐藏外部溯源链接。
- 仓库内置 `competition/blind-review/check.py --repo` 全 Git 跟踪树门禁（扫描全部代码、文档、静态资产文件名与 `.glb` 模型内部 JSON 元数据块），配合 `competition/blind-review/export.py --verify` 可确定性生成逐字节可复核的中性展示资产包。
