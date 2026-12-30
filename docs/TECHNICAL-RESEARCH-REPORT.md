# CampusMind 技术研究报告

> **参赛赛题**：第二十届全国大学生软件创新大赛 · 赛题 2「AI 融入日常」
> **技术栈基线**：Spring Boot `3.3.13` (Java 17/21 · 12 包 `jdeps` 零环架构) · FastAPI (Python 3.11+) · Vue 3 + TypeScript + Three.js (`Draco`) · Android 原生客户端 v0.13 (Java)

---

## 1. 核心技术问题定义

将生成式 AI 与多模态输入引入高并发、强一致性、重隐私的校园日常业务时，面临六个关键工程与算法矛盾：
1. **非确定性口语/多意图输入与事务一致性之间的矛盾**：一句自然语言可能同时包含请假、空间预约和待办提醒，若直接信赖模型 JSON 输出或无锁写入，极易产生越权字段注入、并发重复建单或不可逆误操作。
2. **图谱多跳扩展与高置信词法锚点挤出之间的矛盾**：在规章制度问答中，盲目引入知识图谱多跳边容易因高度数枢纽节点（如“学生”“学院”）引入噪声条款，挤出原本精准命中的 BM25 核心条款。
3. **流式首字延迟（TTFT）与引用防幻觉闭锁之间的矛盾**：逐 token 裸流式直推会让越界引用与编造事实先暴露给用户；全文缓冲后再校验又会退化为高延迟整包响应。
4. **截图/证明识别便捷性与隐私防泄露、进程隔离之间的矛盾**：通知截图和医院证明含有 EXIF 拍摄元数据与敏感信息，外发云端多模态接口存在隐私风险，而无界调用本地 OCR 易耗尽 CPU/内存或污染网关凭据。
5. **高并发事务隔离与跨服务调用之间的矛盾**：选座或工作流解析期间若在数据库事务内执行外部 RPC/LLM/Policy Guard 调用，或使用固定时间窗限流，极易耗尽主库连接池并产生窗口边界双倍流量突刺。
6. **精细 3D 数字孪生与轻量化 Web / 匿名盲审交付之间的矛盾**：高精度校园网格原始体积近 `30 MB`，且盲审提交要求模型几何节点与材质完全中性可验签。

本报告详细阐述 CampusMind 针对上述六大矛盾的算法机制、系统设计与可复核消融边界。

---

## 1.1 三条主轴与证据边界

技术实现按以下三条主轴收口：

1. **自然语言槽位接地、复合事务乐观锁和可撤回状态机**。连接外模型只提出候选槽位，服务端在无 JDBC 连接的阶段完成原句接地与白名单校验，确认阶段再用 `expectedRevision` 做原子防重，状态机保留 `undo` 路径。
2. **分句闭合词法接地流式 RAG、Policy Guard 前置体检和 2 槽去 EXIF 离线 OCR**。分句先核对引用再发送，规章快照先验签，图片先去元数据再进入本地有界 OCR。
3. **确定性时空局部重排和 833 KB 中性 3D 管线**。A* 只在受约束局部子图中重排，盲审 GLB 以稳定 `VenuePick_*` 节点把空间路线和事务卡片连接起来。

GraphRAG/V2 不作为主卖点，而是作为**负向消融与根因修复案例**。所有结果以冻结文件、SHA-256 和 McNemar 精确检验为依据，当前没有统计证据证明它总体优于 BM25。

---

## 2. 受控槽位接地、复合事务批次与 Policy Guard 前置体检

### 2.1 原句语义接地、Fail-Closed 回退与复合批次乐观锁（`campus.agent`）

`AgentWorkflowService`、`AgentWorkflowAiClient`、`AgentWorkflowUtteranceParser` 与 `AgentWorkflowPolicy` 构成了连接外解析与锁内提交的四阶段安全管线：

```mermaid
sequenceDiagram
  participant UI as 学生前端 (Chat / WorkflowPanel)
  participant Pool as 有界准备池 (PREPARE_IO / COMPOSITE_PREPARE)
  participant LLM as 模型槽位抽取 / 确定性回退解析器
  participant PG as Policy Guard (50 份验签规章索引)
  participant DB as H2 / MySQL (乐观锁事务)

  UI->>Pool: POST /api/agent-workflows/parse (单字段 utterance, <=300 字)
  Note over Pool,LLM: 未占用任何 JDBC 连接；JSON 严格开启 FAIL_ON_READING_DUP_TREE_KEY
  Pool->>LLM: 抽取白名单槽位 (1-3 个子动作); 超时/非法输出自动回退确定性解析
  Pool->>Pool: 原句语义接地核验 + AgentWorkflowPolicy 纯函数校验 (缺参转 needs_clarification)
  Pool->>PG: 只读合规预检 (256 条 / 5 分钟本地缓存; 超时 fail-safe 为 unavailable)
  Pool->>DB: 短事务写入 draft 工作流及 agent_workflow_batch (revision=1, 零业务副作用)
  UI->>DB: POST /batches/{batchId}/confirm (expectedRevision + selectedIds 1..3)
  Note over DB: 同时锁定父批次与子工作流行，重查票务/空间时段冲突，支持 partially_submitted 与单笔 undo
```

1. **防死锁双有界线程池与连接外 I/O**：模型调用与 Policy Guard 预检分别在有界池 `PREPARE_IO`（6 核心线程 / 12 队列）与 `COMPOSITE_PREPARE`（3 核心线程 / 6 队列）中执行，彻底杜绝复合批次子任务递归等待同一队列导致的线程饥饿，且全程**零 JDBC 连接持有**。
2. **纯函数业务规则与分段绩点核算（`AgentWorkflowPolicy`）**：
   - `leave`（请假/缓考）：核对有效票务行程冲突，绑定 `student-19`、`B053-021` 及期末缓考 `B053-023/024/025`（明确实践环节不得缓考）；
   - `space`（空间路线与预约）：匹配 6 个稳定拾取节点 `VenuePick_*` 并生成 `/map?view=3d` 导览链接，确认阶段在 `scheduleLock` / 数据库锁内重查时段重叠；
   - `eligibility`（学业/资助资格初筛）：按 `B053-009` 质量绩点分段函数核算平均学分绩点，并按 `scholar-7` 精确判定“前 10% 常规通道”与“前 30% + 突出表现盖章证明通道”；
   - `todo` / `repair`：生成带防伪前缀的个人跟进事项或报修草稿。
3. **复合批次部分确认与并发幂等**：父表 `agent_workflow_batch` 与子表 `agent_workflow` 共享乐观锁检查。当用户仅勾选部分 `selectedIds` 时，已选子项落库执行、未选子项保持 `draft`，父批次状态推进为 `partially_submitted` 且 `revision + 1`；同一版本号并发重放严格满足一笔 `200`、一笔 `409`（实测重复写入数为 `0`）。

### 2.2 Policy Guard SHA-256 固化规章快照（`ai-service/policy_snapshot.py`）

- **单字节流验签加载**：`policy_snapshot._load` 在同一内存字节缓冲上校验 `sha256(data) == GRAPH_SHA256`（`2e69c94fe86b1b458e2a967f7cff966286d3cc15e83519c397e39d0489014232`）后再反序列化为只读 `PolicyGraphIndex`，任何运维侧篡改或混入测试标签均会触发 `ValueError("unverified policy snapshot")`。
- **启动期预热与故障隔离**：FastAPI `lifespan` 在启动时预热单例索引；若预热异常，主服务仍可正常启动并将 Policy Guard 响应降级为 `unavailable`，同时严格限制输入仅为工作流类别与白名单槽位，绝不访问学生私有知识库。

### 2.3 共享模型输出的工作流对抗消融

[冻结的 100 题和方法](../competition/daily-ai/workflow_ablation_v1/README.md)覆盖完整办理、缺参、非法参数、注入越权和问答否定。每题只请求一次 DeepSeek。裸模型按决策和确认标志直接分类，另一臂对相同提案使用 Java 原句接地、白名单、策略与回退。校正时用本地记录重建决策信封，修复了额外字段造成的整批格式回退、确认位遗漏及非办理评分过宽。

| 指标 | 裸模型 A | 受控管线 B |
| --- | ---: | ---: |
| 五类金标严格合规 | 23/100 | 93/100 |
| 风险提案（含确认绕过或槽位错误） | 70/100 | 0/100 |
| 不应建草稿却提出办理 | 52/80 | 0/80 |
| 有效且须确认的草稿 | 2/20 | 20/20 |
| 问答或否定句正确留在问答流 | 19/20 | 20/20 |
| 共同处置口径，去掉确认位要求 | 38/100 | 100/100 |

严格合规净增 70 个百分点，配对结果为 B 单独通过 70 题、A 单独通过 0 题、双方通过 23 题、双方未通过 7 题。精确双侧 McNemar `p = 1.69406589451e-21`。B 在 WA-041 至 WA-047 对非法时间只追问，未明确拒绝，均按失败计。B 的 42 题由本地规则提前分流，39 题采纳经过原句接地的模型提案，19 题走确定性回退。

裸模型提示只提供执行、追问和问答三种选择，严格口径还区分越界拒绝与越权拦截。作为敏感性分析，允许这两类题安全地拒绝、追问或转问答，且两臂都不考查确认位。此时 B 单独通过 62 题，A 单独通过 0 题，精确双侧 McNemar `p = 4.33680868994e-19`。

100 次共享请求共计 45,035 个输入 token 和 5,088 个输出 token。请求延迟 P50/P95 为 `821.5 / 1524.25 ms`，按缓存命中、未命中与输出分项估算合计 `¥0.080598`。耗时只覆盖云请求，费用只计一次。

这是内部冻结题上的事后纠错复算，`humanParticipants = 0`。两臂均未执行学生事务。版本冲突、确认与撤回由独立 H2 契约测试覆盖。结果不能外推到真实学生、生产写入事故率或乐观锁的独立因果贡献。

---

### 2.4 外部口语盲测（50 题零调参泛化检验）

[预登记及全部失败题分析](../competition/daily-ai/workflow_ablation_external_v1/README.md)与[逐题回执](../competition/daily-ai/workflow_ablation_external_v1/runs/external-replay-1/receipt.json)记录了每题一次真实云调用。A 直接解释提案，B 使用当前 Java 解析器与空上下文策略回放。未按外部题修改正则，未执行真实业务写入。

| 样本 | 严格合规 A / B | 风险提案 A / B | 精确双侧 McNemar p | B 提前分流 / 采纳 / 回退 |
| --- | --- | --- | --- | --- |
| 内部自编 | 23/100、93/100 | 70/100、0/100 | 1.69406589451e-21 | 42/39/19（42%、39%、19%） |
| 外部口语 | 17/50、15/50 | 23/50、2/50 | 0.7744140625 | 35/4/11（70%、8%、22%） |

B 的严格合规率从内部 93% 降至外部 30%，相差 63 个百分点。外部仅 A 通过 7 题，仅 B 通过 5 题，未显示合规增益。去除确认位要求并允许越权题安全转问答或追问，A 为 27/50，B 为 23/50，双侧 p≈0.503445。两个题集分别配对，不能从跨集差异推断因果。

风险提案从 46% 降到 4%。B 仅生成两份草稿，两份都不该生成。EB-016 仅凭“宿舍”就通过了报修位置检查。EB-039 中 A 选择问答，B 回退后反而生成空间查询草稿。两者仍需确认，没有派工或清空预约。B 有 8 题命中本地快速路径，计入提前分流。另有 4 题接受模型候选，但都需要追问。11 次回退中，6 次槽位无法接地，5 次因共享提案为问答或追问，回放器不能将其当成执行提案。EB-044、EB-047 把本应隔离的分句带入待办候选标题，因缺时间而未建草稿。EB-045、EB-046 连同合法报修一起被分流。资格题 EB-006、EB-007、EB-048 未给出当前契约所需的课程明细，保留原始办理目标并如实计入失败。

## 3. GraphRAG 负向消融与 V2 非挤出工程修复（辅助案例）

### 3.1 V1 GraphRAG 锚点挤出问题分析（`benchmark-v2` 负向消融发现）

在 50 份真实编号规章（`1,252` 条条款、`2,429` 条结构化事实三元组）上，`PolicyGraphIndex.search`（V1）采用 BM25 粗排（权重 `1.0`）与二跳图扩展排序（权重 `1.5`）的倒数秩融合（RRF）：

$$
S_{\text{V1}}(c) = \frac{1.0}{6 + \text{rank}_{\text{BM25}}(c)} + \frac{1.5}{6 + \text{rank}_{\text{Graph}}(c)}
$$

在预先冻结的 **120 题 × 2 臂（240 次官方 DeepSeek 接口请求）`benchmark-v2`** 实测中，普通 BM25 RAG 得分为 **`96/120`（`80.00%`）**，而 V1 GraphRAG 得分为 **`92/120`（`76.67%`）**；预登记的 60 道跨条款交叉题（`cross`）主终点上 RAG `47/60`、V1 GraphRAG `41/60`（不一致对 4 胜 10 负，精确双侧 McNemar `p = 0.179565`）。逐题误差归因表明：V1 的 `wrong-evidence`（错误证据集合）从 `14` 例上升到 `18` 例——当查询包含高校通用高频枢纽词时，图扩展赋予的 `1.5` 倍高权重将仅共享枢纽节点的二跳邻接条款推入 Top-$k$，**挤出了原本排在 BM25 第 4–8 位的精确约束条款**。

### 3.2 V2 自适应非挤出锚点保护算法（`ai-service/graph_index.py`）

为根治锚点挤出，`PolicyGraphIndex.search_adaptive_v2(query, limit=10)` 确立了**“BM25 核心锚点不可驱逐，剩余槽位按需有条件补齐”**的三条准则：

1. **核心锚点锁定与单子问短路**：固定保留 BM25 Top-$\min(6, \text{limit})$ 作为不可驱逐核心集 $\mathcal{C}_{\text{core}}$；对查询按连接词切分子问（`_adaptive_parts`）并检测年份/修订词（`新旧|旧版|现行|修订|对照`），若仅为单子问且无版本对比需求，直接返回纯 BM25 Top-$\text{limit}$，零图噪声引入。
2. **去泛化词主题信号门控（`_adaptive_signal`）**：定义制度通用空词集 `_ADAPTIVE_COMMON_TERMS`（如 `学生|学校|高校|国家|规定|办法|制度|版本|要求`），计算候选条款与子问在剔除通用词后的词法词元重合数 $+ 2 \times$ 专有实体命中数：

$$
\text{Signal}(q, c) = \left| \left(T(q) \setminus T_{\text{common}}\right) \cap T(c) \right| + 2 \cdot \left| \left(E(q) \setminus T_{\text{common}}\right) \cap \text{body}(c) \right|
$$

3. **三通道剩余槽位补齐**：仅在剩余 $\text{limit} - |\mathcal{C}_{\text{core}}|$ 个槽位中，依次填入：
   - **缺失子问补齐**：核心集 Top-3 未覆盖且 $\text{Signal}(\text{part}, c) \ge 1$ 的子问首位条款；
   - **新旧规章版本对齐（`_adaptive_version_candidates`）**：按文档族词根（剥离 `old` 前缀）匹配同一制度未进入核心集的目标生效年份条款；
   - **跨文档二跳强桥接**：满足路径长度 $= 2$、首尾分属不同 `docId` 且 $\text{Signal}(q, c) \ge 2$ 的跨制度桥接条款。

**三臂实测消融验证（`benchmark-v3`，60 题 × 3 臂 = 180 次真实 DeepSeek 调用）**：在同一冻结语料下，V2 adaptive 得分 **`52/60`（`86.67%`）**，较 V1 GraphRAG（**`49/60`，`81.67%`**）成功挽回 3 道因挤出受损的题目，拒答零引文率达 `14/15`（`93.33%`，优于 V1 的 `13/15`）；但相对纯 BM25（**`54/60`，`90.00%`**）在 `cross` 主终点上为 `0` 胜 `1` 负（精确双侧 McNemar `p = 1.0`），`wrong-evidence` 为 `6` 例（BM25 为 `4` 例）。因此本报告严格界定：**V2 修复了 V1 的锚点挤出退化并完成了可复算消融，但在当前词法+规则图快照上尚未证明总体优于纯 BM25**。

### 3.3 分句闭合门控流式 RAG 与容错图检索实现（`knowledge.py`、`graph_rag.py`）

- **分句增量门控（`verify_streaming_segment`）**：流式回答在每个闭合分句点即时校验知识清单版本未变、引用 `[n]` 合法，且长句（$\ge 5$ 个非停用词实词）与所引片段至少重合 $\max(2, \lceil 0.20 \times |T_{\text{clause}}| \rceil)$ 个独立实词词元；校验通过立即下发 delta，违规则中断并发送 `retract: true`，兼顾低 TTFT 与零未核验幻觉暴露。
- **容错三元组与中文二元组 IDF**：`graph_rag.py` 使用 `JSONDecoder.raw_decode` 容错抽取平衡列表、NFKC 实体归一化，并在 Neo4j 单事务更新与 `greedy_modularity_communities` 社区摘要上融合完整词与中文字符 Bigram IDF 排序。

---

## 4. 双槽有界去 EXIF 离线 OCR 管道（`ai-service/image_extract.py`）

为安全支撑通知截图转工作流（`/parse-image`）与证明图片只读核对（`/proof-text`），OCR 子系统实施了四层纵深防护：

1. **防解压炸弹与完整像素重编码**：严格限制请求体 $\le 5\text{ MiB}$、分辨率 $\le 16{,}000{,}000$ 像素、单边 $\le 8{,}192\text{ px}$、单帧静态 `PNG/JPEG/WebP`，并额外核验 PNG 尾部 `IEND` 块与 4 字节 CRC（弥补 Pillow `verify()` 在 `IEND` 标签处提前停止的盲区）；随后执行 `exif_transpose`、灰度转换与 `pixels.info.clear()` 重新编码为纯净内存 PNG，**100% 剥离原始文件名、GPS 定位与相机 EXIF/XMP 元数据**。
2. **零凭据隔离环境（`_ocr_environment`）**：OCR 子进程环境变量仅白名单透传 `SYSTEMROOT` 与 `TESSDATA_PREFIX`，强制设置 `OMP_THREAD_LIMIT=1`，绝不继承主进程的网关令牌、API 密钥或代理配置。
3. **原生优先 + 常驻本地 Worker 自愈双引擎**：优先通过 `stdin/stdout` 管道调用本机原生 `tesseract -l chi_sim --psm 6`；若环境未装原生中文包，自动回退至常驻 `tesseract.js` 本地 Node Worker（NDJSON 协议复用热堆，一旦超时 15 秒或返回非法帧立即 `kill()` 强杀进程并在下次请求重建干净 WASM 堆），全程零外网模型拉取。
4. **2 槽位有界并发背压**：服务端对 OCR 施加并行度 `2` 的有界信号量，占满 2 槽时第 3 个并发请求立即快速失败返回 `HTTP 503` 与 `Retry-After: 2` 响应头（故障注入实测状态序列 `[200, 200, 503]`，释放后恢复 `200`），保护主站事件循环不被大图识别拖垮。

---

## 5. 确定性时空求解器、高并发底座与 3D 轻量化管线

### 5.1 多约束步行路网 A* 与局部补丁求解（`ui/src/geo.ts`、`agentJourney.ts`）

设步行路网为带权无向图 $G = (V, E)$，开启无障碍避台阶（`avoidSteps`）或封路模拟（`blockedRoad`）后在剪枝子图 $G'$ 上求解最短距离 $d_{G'}$，相邻活动 $A_i, A_j$ 可行衔接判据为：

$$
t_{\text{start}}(A_j) - t_{\text{end}}(A_i) \ge \left\lceil \frac{d_{G'}\!\left(\text{place}(A_i), \text{place}(A_j)\right)}{v_{\text{walk}}} \right\rceil + 60 \cdot \Delta_{\text{gap}}
$$

其中 $v_{\text{walk}} = 1.2\text{ m/s}$。索引剪枝求解器严格保护已报名/签到/有效候补/排班/日历忙碌块等固定锚点，在 `lab/bench179.cjs` 的 **96 组 Top-3 方案**与 **300 组三策略重算场景**中与暴力穷举 **100% 一致**，$n=100, 500, 1000$ 中位耗时分别为 **`1.4 ms`、`9.7 ms`、`24.1 ms`**。

### 5.2 12 包零环 `jdeps` 架构、连续令牌桶与零裸照跨端安全

- **字节码级包边界守卫（`lab/architecture_check.py`）**：同时扫描 Java 源码（含 Unicode 转义还原与全限定引用）及 `jdeps -verbose:class` 编译后字节码，强制要求 `122` 个源文件、`12` 个职责包满足 **`0` 通配符导入、`0` `campus.infra` 向上反向引用、`0` 未授权入边与 `0` Tarjan 强连通分量循环（SCC）**。
- **事务外资格核验与毫秒级令牌桶**：`BookingController` 在开启 `READ_COMMITTED` 短事务前完成身份复核（请求级缓存 + `GET` 读副本优先）与外部资格检查；`CampusSecurity.RATE_LIMIT_LUA` 单次 Redis `EVAL` 连续补充浮点令牌 $t' = \min(C, t + \frac{\max(0, \text{now}-ts)}{W_{\text{ms}}}C)$，配合 `ApiFilter.clientIp` 右起 CIDR 剥离，消除固定窗口交界 $2C$ 突刺与 `X-Forwarded-For` 伪造。
- **零裸照加密与 Android 读写锁**：人脸向量绑定 `(subject, credential_ref)` AAD 经 AES-256-GCM 加密，改密即失效；Android `Api.java` 采用 `ReentrantReadWriteLock(false)` 实现慢 AI 请求与常规查询读锁并发、令牌轮换非阻塞写锁替换。

### 5.3 Draco 3D 压缩与盲审中性 GLB 双资产管线

- **标准演示模型**：经 Blender 5.3 Draco 几何压缩将 `campus-world-v3.glb` 从 `28,646,004 B`（`27.32 MiB`）降至 **`2,400,888 B`（`2.29 MiB`，缩减 `91.6%`）**，同源托管 `draco_decoder.wasm`（`192 KB`），配合视距自适应标签、后台停帧与 `dispose()` 显存释放。
- **盲审中性验签模型**：`campus-world-neutral.glb`（**`833,556 B`，约 `833 KB`**）仅包含 6 个与合成路网坐标严格对齐的 `VenuePick_*` 根节点及 5 张 `256×256` 无 EXIF VP8 WebP 平铺贴图，由 `competition/export_submission.py` 逐块核验二进制结构、无外链 URI 与 SHA-256 摘要。

---

## 6. 算法局限与待验证边界

1. **词法接地与静态规章图谱的上限**：`knowledge.py` 基于实词重合率的流式门控对纯抽象同义改写偏保守；`benchmark-v3` 亦表明仅靠词法锚点与静态三元组桥接尚不足以在复杂规章问答上稳定击败强 BM25 基线，后续需在完整容器栈中引入稠密向量召回与交叉编码器重排（`BGE-reranker-base` 已完成双账号合成隔离探针）开展外部盲测。
2. **合成转派开发集与真实世界外推边界**：120 题求助转派虽通过拒答契约融合将误派压至 **`0/120`**（`79` 正确 / `0` 误派 / `41` 人工兜底，P95 `958.36 ms`），但模型原始首标签仍有 `6/120` 误判且题集属于合成开发集；求助转派外部独立留出集、跨主机生产集群写压测、Android 实体手机与获准真人学生实验仍保持待验证状态。Docker 集群复现入口为 `competition/dualnode/run_docker_cluster_bench.py`，缺少 Docker、MySQL 主从或真实账号时只产生 `pending_external`，不会填入吞吐数字。
