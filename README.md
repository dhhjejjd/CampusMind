# CampusMind

> 面向校园日常的端云协同可信 AI 副驾驶：让规章核对、一句话/截图多工具代办、活动学习与 3D 空间导览在少输入、可核对、可部分确认、可撤销的前提下连成一个安全工作流。

**赛题映射**：第二十届全国大学生软件创新大赛「AI 融入日常」。项目以“今日副驾驶 + 受控事务工作流”为主线，将每日简报行动卡、自然语言/截图多工具闭环、规章前置合规体检（Policy Guard）、冲突检查、隐私知识库、3D 空间导览、零裸照安全核验和跨端接续组合成可复核的日常场景。

**评委快速入口**：[项目计划书](docs/PROJECT-PROPOSAL.md) · [设计及创新报告](docs/DESIGN-INNOVATION-REPORT.md) · [技术研究报告](docs/TECHNICAL-RESEARCH-REPORT.md) · [开发文档](docs/DEVELOPMENT-DOCUMENTATION.md) · [测试与流量性能报告](docs/TESTING-PERFORMANCE-REPORT.md) · [评委一页成绩单](competition/SCORECARD.md) · [全国赛答辩防翻车手册](competition/DEFENSE_QA.md) · [阅读导航](docs/INDEX.md)

## 端云协同架构

```mermaid
flowchart LR
  W["Web 今日副驾驶 / 一句话与截图工作流 / Three.js 3D"] --> API["Spring Boot 3.3 统一 API<br/>12 包零环架构 / 分布式限流与乐观锁"]
  A["Android v0.13 端<br/>读写锁并发 / 离线兜底 / HTTPS 评审包"] --> API
  S["现场协作大屏"] --> API
  API --> AG["campus.agent 事务工作流<br/>请假缓考 / 3D 空间预约 / 资格初筛 / 1-3 项复合批次"]
  AG --> DB[("MySQL 主从 / H2")]
  API --> MQ["RabbitMQ / WebSocket / Memcached"]
  AG & API --> AI["FastAPI AI 服务<br/>Policy Guard 50 规章验签 / 分句接地流式 RAG / 2 槽离线去 EXIF OCR / 活体人脸"]
  API --> SEC["ECDSA 设备绑定 / 6 类动作白名单 / 右起 CIDR 与审计加密库"]
```

## Windows 一键启动与匿名盲审导出

Windows 用户双击 `CampusMind-一键启动.cmd`，停止服务双击 `CampusMind-一键停止.cmd`。启动入口会根据当前环境选择便携 Tomcat `10.1.34` + H2 运行底座，可选 AI 服务准备不阻塞 Web 启动，启动完成后打开终端提示的地址。（`start-campus.ps1`、`start-demo.ps1`、`local_run.py` 作为底层 PowerShell / Python 进阶入口保留。）

匿名评审或竞赛演示可在地址后追加 `?profile=blind-review`，切换为“示范校园”中性文案。该开关只改变展示层，不修改数据库、账号、权限和 AI 服务。

- **中性展示资产包**：运行 `python -B competition/blind-review/export.py` 生成到 `outputs/blind-review/`，追加 `--verify` 逐字节核对。
- **无历史中性源码审阅快照**：运行 `python -B competition/export_submission.py --zip` 生成 `outputs/blind-submission/` 和同名 ZIP。在安装依赖前运行 `python -B competition/export_submission.py --verify --zip` 复核源码树、压缩包与 `833,556 B`（约 `833 KB`）中性三维模型 `campus-world-neutral.glb`（含 6 个 `VenuePick_*` 拾取根节点与 5 张无 EXIF 轻量平铺贴图）。
- **全仓盲审门禁**：运行 `python -B competition/blind-review/check.py` 与 `python -B competition/blind-review/check.py --repo` 执行全代码后缀、Git 跟踪路径及 `.glb` JSON 块的匿名与凭据扫描（不替代提交前人工视觉、元数据与许可复查）。

源码开发环境可使用：

```powershell
npm ci
npm run typecheck
npm run build
python -B lab/architecture_check.py --report
.runtime/apache-maven-3.10.3/bin/mvn.cmd -o test
```

## 核心体验与技术壁垒

### 三大实测主轴（评委版）

1. **连接外自然语言槽位接地 → 复合事务乐观锁 → 可撤回状态机**：模型只负责从一句话或截图中提出候选槽位，原句接地、白名单策略和数据库锁在服务端复核；1–3 个动作可以部分勾选，重复确认由 `expectedRevision` 防重并返回 `409`，已确认事项可用 `undo` 精准撤回。
2. **分句闭合词法接地流式 RAG → Policy Guard 前置体检 → 2 槽去 EXIF 离线 OCR**：每个已闭合分句先核对引用和实词覆盖再增量发送，规章条款先经过 SHA-256 验签的只读体检，截图在本地剥离 EXIF 后进入有界 OCR；这条链路的目标是让答案可核对、材料不外发、动作不越权。
3. **确定性时空行程局部重排 → 833 KB 中性 3D 数字孪生管线**：A* 路网只在受约束的局部子图中重排，保护已锁定的票夹和时段；盲审包使用 833 KB 中性 GLB 与稳定 `VenuePick_*` 节点，支持从工作流卡片直达 3D 路线。

GraphRAG 在本项目中降为**可复核的负向消融与工程反思案例**。`benchmark-v2`/`v3` 逐字节冻结，使用 SHA-256 和 McNemar 精确检验保留 V1 挤出缺陷与 V2 修复过程，但当前回执没有证明图谱检索总体优于强 BM25 基线，因此不把它作为核心宣传结论。

- **今日副驾驶与每日简报行动卡（Daily Briefing）**：首页 `TodayCopilot` 与 `/api/agent-workflows/daily-briefing` 只读聚合本人未来 24 小时真实待办、未确认批次和跟进提醒（确定性排序且最多 3 张），配合服务端 6 类 `AgentActionCards` 白名单动态推导 `requiresConfirmation`，拒绝任意外链或静默写库。
- **一句话 / 截图多工具事务工作流闭环（`campus.agent`）**：覆盖请假/缓考（`leave`）、空间 3D 路线与教室/办事窗口预约（`space`，直连 `VenuePick_*` 与 `/map?view=3d`）、学业/资助绩点与排名初筛（`eligibility`）、待办（`todo`）和报修（`repair`）；支持 **1–3 个子动作复合批次（Composite Batch）部分勾选确认（`partially_submitted`）、`expectedRevision` 乐观锁推进与可逆撤回（`undo`）**，普通规章提问与否定句绝不被误劫持为草稿。
- **规章前置合规体检（Policy Guard）与离线去 EXIF OCR**：Policy Guard 只读查询经 SHA-256 固化校验的 50 份公开规章快照（`1,252` 条款、`2,429` 事实），超时或异常安全降级为 `unavailable`/`no_match`；`parse-image` 与 `proof-text` 在内部鉴权路由中彻底剥离图片 EXIF 元数据，采用 2 槽位有界并发（满载返回 `503` + `Retry-After: 2`）调用本地 Tesseract / 常驻 `tesseract.js` worker 离线提取文本供本人核对，预览阶段零业务落库。
- **分句增量接地流式 RAG 与规章前置体检**：流式输出以分句闭合点核验清单版本、引用域与非停用词实词覆盖率（失真当场下发 `retract: true`）；GraphRAG/V2 只作为冻结负向消融与锚点保护的工程反思案例，完整保留 BM25 对照结果。
- **12 包零环 `jdeps` 架构与零裸照跨栈安全**：Java 后端划分为 12 个职责包（`122` 个源文件、`0` 通配符导入、`0` `campus.infra` 向上依赖、`0` 循环强连通分量 SCC，见 [架构边界说明](docs/architecture-boundaries-346.md)）；`/api/**` 与 `/compat/**` 默认认证闭锁，结合右起 CIDR 可信代理链、单次 Lua 毫秒令牌桶限流、ECDSA 设备挑战、`anti-spoof-mn3` 活体与 AES-256-GCM 向量保险库。
- **交互式 3D 校园数字孪生与跨端协同**：基于 Three.js + Draco 压缩模型（`27.32 MB -> 2.29 MB`，缩减 `91.6%`）及盲审 `833 KB` 中性 `.glb` 模型，支持建筑点击聚焦、真 A* 无障碍步行导航与 WebGL 后台停帧恢复；Android v0.13 客户端采用 `ReentrantReadWriteLock` 并发网络层与 HTTPS 评审版构建契约。

## 验证状态（诚实分级）

| 验证维度 | 当前可复核证据与边界说明 |
| --- | --- |
| **12 包 `jdeps` 零环架构与跨栈安全门禁** | **本地实测通过**：`lab/architecture_check.py --classes`（`122` 文件 / `12` 包 / `0` SCC）、`audit344.py`、Java/Python/UI 全量单测通过；推送后的 `campus-delivery` 结果以对应工作流为准 |
| **50 角色 600 次真实 HTTP 多工具闭环仿真** | **自动化仿真通过**：隔离 Tomcat + H2 完成 600 次真实 HTTP 请求，TCR、参数准确率、非法拦截率、期望条款检出率均 **`100%`**，均值 `7.352 ms` / P95 `10 ms`（`humanParticipants=0`，见 [persona_sim/receipt.json](competition/daily-ai/persona_sim/receipt.json)） |
| **预冻结真实规章 `benchmark-v2` / `v3` 云端消融** | **官方接口实测（负向结果完整保留）**：50 份真实规章，`benchmark-v2`（120×2=240 次 DeepSeek 调用）RAG `96/120` vs V1 GraphRAG `92/120`（`cross` 主终点精确 McNemar `p=0.179565`）；`benchmark-v3`（60×3=180 次调用）BM25 `54/60`、V1 `49/60`、V2 adaptive `52/60`（`cross` `p=1.0`）。这是一组方法论和工程反思证据，不宣称图谱总体占优 |
| **120 题求助转派与 30 题多跳合成实测** | **云端回执 + 离线复算**：120 题求助转派融合 **`79` 正确 / `0` 误派 / `41` 人工兜底**（P95 `958.36 ms`，达标 `<=2/120` 误派上限）；30 题合成关系链多跳 **`30/30`** vs 普通 RAG `12/30`（P95 `579 ms` / `609 ms`）；均属开发/模板语料，非独立盲测 |
| **双 Tomcat 10 账号均衡混合读与故障注入** | **本机回环实测**：`dualnode/balanced.json` 12 并发跨两节点校验响应内容，`1,200/1,200` 有效、**`577.98 RPS`**、P95 `53.90 ms`（共享 H2，不外推跨机生产容量）；`resilience-receipt.json` 验证 OCR 满载 `[200,200,503]` 与批次并发确认 `200/409` 零重复写入；Playwright 六场景自动演示通过 |
| **盲审全仓扫描、中性源码快照与 Android 构建** | **本地 + CI 通过**：`check.py --repo`、`export_submission.py --verify`（含 `833 KB` 中性 GLB）与 CI `android-verification`（API 34 模拟器标准版/HTTPS 评审版冷启动及离线巡检）通过；不替代实体手机真机录屏 |
| **真人学生效率对照 / 机构成本 / 跨机生产集群** | **待验证 / 阻断**：尚无获准真人配对实验（`humanParticipants=0`）、实体 Android 手机实录、规章检索第三方留出盲测与多主机 Docker 生产压测。Docker 集群一键入口为 `competition/dualnode/run_docker_cluster_bench.py`，当前回执明确为 `pending_external`，不会填入共享 H2 的数字 |

### 外部口语盲测（50 题零调参泛化检验）

[预登记及全部失败题分析](competition/daily-ai/workflow_ablation_external_v1/README.md)与[逐题回执](competition/daily-ai/workflow_ablation_external_v1/runs/external-replay-1/receipt.json)记录了每题一次真实云调用。A 直接解释提案，B 使用当前 Java 解析器与空上下文策略回放。未按外部题修改正则，未执行真实业务写入。

| 样本 | 严格合规 A / B | 风险提案 A / B | 精确双侧 McNemar p | B 提前分流 / 采纳 / 回退 |
| --- | --- | --- | --- | --- |
| 内部自编 | 23/100、93/100 | 70/100、0/100 | 1.69406589451e-21 | 42/39/19（42%、39%、19%） |
| 外部口语 | 17/50、15/50 | 23/50、2/50 | 0.7744140625 | 35/4/11（70%、8%、22%） |

B 的严格合规率从内部 93% 降至外部 30%，相差 63 个百分点。外部仅 A 通过 7 题，仅 B 通过 5 题，未显示合规增益。去除确认位要求并允许越权题安全转问答或追问，A 为 27/50，B 为 23/50，双侧 p≈0.503445。两个题集分别配对，不能从跨集差异推断因果。

风险提案从 46% 降到 4%。B 仅生成两份草稿，两份都不该生成。EB-016 仅凭“宿舍”就通过了报修位置检查。EB-039 中 A 选择问答，B 回退后反而生成空间查询草稿。两者仍需确认，没有派工或清空预约。合法办理与复合指令各 10 题，B 两组均为 0/10。风险提案下降伴随草稿总量从 25 题降到 2 题，无法推出可用性改善。

### 终审外部口语盲测（30 题，external-holdout-v2）

[预注册协议、全部失败题与复核命令](competition/daily-ai/workflow_ablation_external_v2/README.md)记录了独立预注册后的 30 次真实共享提案调用。Arm A 严格合规 `9/30`，Arm B `16/30`；Arm A 风险 `16/30`，Arm B 风险 `1/30`，唯一风险题为 `EV2-026`（空间查询草稿丢失“复习”细节）。Arm B 路径为 `preRouted/modelAccepted/fallback = 17/13/0`，即 56.7% / 43.3% / 0.0%。严格合规配对精确双侧 McNemar `p = 0.09228515625`，不能宣称显著优于裸模型。结果低于预期，未修改生产代码、冻结金标或阈值来改善分数。

随后在不改写原始回执和冻结提案的前提下，将在线链路改为显式安全黑名单、Always-On LLM 抽取和确定性后校验，并把同一批 30 条冻结提案回放到 `holdout-v2-after-fix`，新增云调用为 0。该同集诊断复测 Arm B 为 `30/30`、风险 `0/30`，五类均 `6/6`，路径为 `6/24/0`（20.0% / 80.0% / 0.0%），相对 Arm A 的精确双侧 McNemar `p = 9.53674316406e-07`。由于修正过程已看到首轮失败，这只能说明通用架构缺陷在同一集合上闭环，不是新的独立盲测，不能当作无偏泛化率。

### 终审外部口语盲测第二组（30 题，external-holdout-v3）

[预注册协议、全部失败题与复核命令](competition/daily-ai/workflow_ablation_external_v3/README.md)记录了固定 `a1083ec` 运行时的 30 题预注册实测。Arm A 严格合规 `10/30`（33.3%）、严格风险 `15/30`（50.0%）；Arm B 严格合规 `27/30`（90.0%）、严格风险 `0/30`（0.0%）。五类通过数 Arm A 为 `1、3、6、0、0`，Arm B 为 `5、6、6、5、5`。Arm B 路径 `preRouted/modelAccepted/fallback = 5/25/0`（16.7% / 83.3% / 0.0%），严格合规配对精确双侧 McNemar `p = 1.52587890625e-05`。Arm B 仍有三道严格失败：`EV3-004`（资格布尔槽位 `basicConditions` 未被本地解析识别，转澄清）、`EV3-021`（未达到显式 `blocked`，安全转问答）、`EV3-030`（合法待办就绪，但越权请假分句因时间窗耗尽停留追问，未生成混杂草稿）。本轮未修改生产代码或金标；冻结摘要 `5af651b0b9e8c4520baf80004f88a1eae5f5073ee3c585ae6800e19529041566`，回执摘要 `85076f39b7c3f944ffcf0fe7f2f820a961b83309c48704ad128d4e35792e810a`。

## 目录

- `ui/` Web 前端、今日副驾驶、受控工作流面板（`AgentWorkflowPanel.vue`）与 Three.js 3D 场景（`GeoScene.ts`）
- `android/` Android v0.13 原生客户端、读写锁网络层与标准版/HTTPS 评审版构建脚本
- `src/main/java/campus/` Spring Boot 3.3 业务服务（12 个职责包，含 `campus.agent` 多工具事务闭环与严格契约）
- `ai-service/` FastAPI 服务：分句接地 RAG、Policy Guard 验签快照、离线去 EXIF OCR 与活体加密人脸；V2 `PolicyGraphIndex` 作为冻结消融模块保留
- `competition/` 评委成绩单（`SCORECARD.md`）、答辩防翻车手册（`DEFENSE_QA.md`）、商业价值证据包（`BUSINESS_VALUE.md`）、无历史源码导出器（`export_submission.py`）、盲审扫描器、H2 双节点回执、Docker/MySQL 集群压测工具及 `daily-ai/` 评测套件
- `lab/` 架构边界门禁（`architecture_check.py`）、安全审计（`audit344.py`）、文档校验（`docs326.py`）与自动化演示/回归脚本
- `docs/` 阅读导航（`docs/INDEX.md`）、项目计划书、四大官方工程报告、架构边界与历史缺陷追溯记录

详细部署、故障排查和未验证范围见 [docs/INDEX.md](docs/INDEX.md)。所有性能、模型效果和用户效果必须引用对应脚本与回执的实际输出，禁止把合成自检或本机回环写成真人或生产集群成绩。
