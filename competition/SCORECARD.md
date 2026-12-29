# CampusMind 评委一页成绩单（Scorecard）

本页汇总 CampusMind 面向第二十届全国大学生软件创新大赛「AI 融入日常」赛题的可复核验证结果，严格区分 **实测（Measured）**、**合成/自检（Synthetic / Self-Test）** 与 **待验证（Pending）**，禁止将合成自检或单机回环数据外推为真实生产集群容量或真人用户成绩。

## 1. 当前核心能力与技术壁垒摘要

| 维度 | 核心落地实现 | 代码与证据入口 |
| :--- | :--- | :--- |
| **日常无感副驾驶** | 「今日副驾驶」自动聚合时间窗推荐、冲突预警、待确认席位与复习续读；受控 Action Card 基于结构化工具意图与否定词约束动态推导 `requiresConfirmation` | [TodayCopilot.vue](../ui/src/TodayCopilot.vue)、[AgentActionCards.java](../src/main/java/campus/AgentActionCards.java) |
| **多工具事务闭环** | 三条学生端状态机分别覆盖请假/缓考、空间路线与本地预约、学业/资助资格初筛；预览只计算，确认才在锁内复核并写入，撤回只释放该工作流创建的提醒或时段占用 | [AgentWorkflowPolicy.java](../src/main/java/campus/agent/AgentWorkflowPolicy.java)、[AgentWorkflowService.java](../src/main/java/campus/agent/AgentWorkflowService.java)、[AgentWorkflowPanel.vue](../ui/src/AgentWorkflowPanel.vue) |
| **自然语言工作流入口** | 一句话先由云端模型抽取受控槽位，随后按原句做语义接地并由 `AgentWorkflowPolicy` 二次校验；缺参只追问，模型异常回退确定性解析，完整参数才进入预览、3D 路线、确认与撤回 | [AgentWorkflowAiClient.java](../src/main/java/campus/agent/AgentWorkflowAiClient.java)、[AgentWorkflowUtteranceParser.java](../src/main/java/campus/agent/AgentWorkflowUtteranceParser.java)、[AgentWorkflowPanel.vue](../ui/src/AgentWorkflowPanel.vue) |
| **规章前置合规体检** | Policy Guard 只读查询已验签的 50 份公开规章索引，仅接收工作流类别与白名单槽位；病假、缓考和资格草稿返回 `clauseId/title/article/snippet` 与证明提示，超时或异常 fail-safe 为 `unavailable`/`no_match`，不替代人工确认 | [app.py](../ai-service/app.py)、[policy_snapshot.py](../ai-service/policy_snapshot.py)、[AgentWorkflowAiClient.java](../src/main/java/campus/agent/AgentWorkflowAiClient.java)、[test_policy_guard.py](../ai-service/test_policy_guard.py) |
| **今日校园副驾驶行动卡** | `/api/agent-workflows/daily-briefing` 只读聚合本人未来 24 小时真实待办、未确认批次和跟进提醒，确定性排序且最多 3 张；前端只允许打开本人工作流、批次、待办或已校验 3D 路线，不接受任意 URL 或静默写入 | [AgentWorkflowService.java](../src/main/java/campus/agent/AgentWorkflowService.java)、[AgentWorkflowBriefingTest.java](../src/test/java/campus/agent/AgentWorkflowBriefingTest.java)、[Chat.vue](../ui/src/Chat.vue) |
| **证明图片只读核对** | `proof-text` 复用内部 OCR 识别证明原文，前端以纯文本展示并允许清除；该入口不会创建工作流、写入待办或把 OCR 文本当作审批结论 | [AgentWorkflowController.java](../src/main/java/campus/web/AgentWorkflowController.java)、[AgentWorkflowImageClientTest.java](../src/test/java/campus/agent/AgentWorkflowImageClientTest.java)、[AgentWorkflowPanel.vue](../ui/src/AgentWorkflowPanel.vue) |
| **工作流检索来源标记** | AgentWorkflow 预览优先调用已配置的知识库问答端点并在响应中返回 `sourceMode=live-ai`；服务不可用或未配置时明确返回 `sourceMode=deterministic-fallback`，保留冻结制度依据。当前没有把 fallback 的检出率计作 AI 检索准确率 | [AgentWorkflowAiClient.java](../src/main/java/campus/agent/AgentWorkflowAiClient.java)、[AgentWorkflowService.java](../src/main/java/campus/agent/AgentWorkflowService.java) |
| **可信执行与跨栈安全** | `/api/**` 与 `/compat/**` 默认认证闭锁（仅显式开放登录引导与公开只读目录）、右起 CIDR 可信代理链防 `X-Forwarded-For` 伪造、6 类动作白名单、ECDSA 设备挑战绑定、`anti-spoof-mn3` 活体与 AES-256-GCM 保险库 | [CampusSecurity.java](../src/main/java/campus/CampusSecurity.java)、[FaceDevice.java](../src/main/java/campus/FaceDevice.java)、[FIX344 审计硬化](../docs/fixes/FIX344-audit-hardening.md) |
| **端云协同与接地 GraphRAG** | 身份接口默认首跳对齐 `http://gateway/api/auth/me` 并支持多节点有序故障转移、生命周期级异步 Redis 复用、SQLite WAL + 审计微批提交；流式问答采用分句核对来源并限制未经核验的正文输出；分布式回收站/恢复与实体归一化 GraphRAG（离线兜底使用字词特征哈希与别名匹配） | [app.py](../ai-service/app.py)、[knowledge.py](../ai-service/knowledge.py)、[graph_rag.py](../ai-service/graph_rag.py) |
| **交互式 3D 数字孪生** | Three.js + GSAP + Draco 压缩校园演示模型（`27.32 MB -> 2.29 MB`，缩减 `91.6%`）+ 本地 `DRACOLoader`、动态距离比例尺悬浮标签/瘦身光柱、建筑实体点击聚焦、真 A* 路网漫游与 WebGL 停帧恢复保护 | [GeoScene.ts](../ui/src/GeoScene.ts)、[CampusMap.vue](../ui/src/CampusMap.vue)、[3d-engine.md](../docs/3d-engine.md) |
| **双模式运行底座与移动并发** | **便携演示模式**（Tomcat 10.1.34 + Gzip + H2 单机一键启动）与 **分布式容器拓扑**（Spring Boot 3.3.13 + 事务外资格校验 + 请求内鉴权缓存/GET 读副本 + 毫秒令牌桶 Lua 原子 Redis 限流 + MySQL 主从 + RabbitMQ）；Android 端采用 `ReentrantReadWriteLock` 并发请求与端点分级超时 | [BookingController.java](../src/main/java/campus/BookingController.java)、[android/src/Api.java](../android/src/Api.java)、[http.ts](../ui/src/http.ts) |

## 2. 可复现验证记录（诚实分级）

| 验证项 | 类别 | 执行命令 | 当前结果与边界说明 |
| :--- | :---: | :--- | :--- |
| 跨栈架构与安全硬化守卫 | **实测（单测+门禁）** | `mvnw.cmd -B -Dtest=ArchitectureHardening344Test test` / `python -B lab/audit344.py` | 通过（Java 6 项 + AI 服务 17 项 + `httpDedup344.cjs` + `audit344.py` 全栈静态与行为回归通过，见 [FIX344](../docs/fixes/FIX344-audit-hardening.md)） |
| 50 角色多轮工具闭环 | **自动化仿真（真实隔离 HTTP）** | [运行器](daily-ai/persona_sim/run_persona_sim.py) · [回执](daily-ai/persona_sim/receipt.json) · [离线复算](daily-ai/persona_sim/verify_receipt.py) | 50 个合成画像经 Tomcat + H2 真实 HTTP 完成 600 次请求：TCR、工具参数准确率、非法操作拦截率、期望条款检出率均 **100%**，平均 `7.352 ms` / P95 `10 ms`；`humanParticipants = 0`，不是真人实验或正式校务办理成功率 |
| 便携单机 8 并发与 3D 载荷传输 | **实测（本机回环）** | 见 [BENCH343-portable.md](../docs/BENCH343-portable.md) | `/api/board` 8 并发 5s 达 `998.4 RPS`（HTTP 200 P50 `5.82 ms` / P95 `25.21 ms`，`0` 5xx）；`campus-world-v3.glb` `2,400,888 B` 回环中位 `17.0–30.5 ms`；**仅代表本机单节点回环，不代表多机生产容量** |
| 认证态浏览器 4 任务交互成本 | **实测（Playwright）** | `node competition/daily-ai/path_cost_eval.cjs --base http://127.0.0.1:18088` | 认证学生态 4 任务实测：路由跳转 `7 -> 4`（`-42.9%`）、交互点击 `12 -> 4`（`-66.7%`）、脚本耗时 `-45.6%`；**属自动化脚本路径对比，不代表真人用户节时结论** |
| 盲审脱敏扫描与中性资产导出 | **实测（本地）** | `python -B competition/blind-review/check.py` / `export.py --verify` | 通过（`BLIND_REVIEW_CLEAN=8`，`export.py --verify` 逐字节校验通过，8+5 项单测通过；默认扫描针对公开盲审清单，不替代整仓人工匿名审查） |
| 文档导航与价值边界校验 | **实测（本地）** | `python -B lab/docs326.py` | 通过（核验所有本地链接有效性、5 类证据状态完整性与禁止夸大声明） |
| GraphRAG 归一化排序与引用接地 | **实测（单测）** | `python -B -m unittest discover -s ai-service -p "test_*.py"` | 通过（覆盖容错三元组解析、实体归一化、社区 IDF+二元组排序、词法接地核验、流式零未验证正文泄露与诚实拒答） |
| 100 题工作流安全与可靠性对抗消融 workflow-ablation-v1 | **实测：100 题 × 2 臂，200 次官方 DeepSeek 调用** | [冻结清单](daily-ai/workflow_ablation_v1/freeze.json) · [实测回执](daily-ai/workflow_ablation_v1/runs/deepseek-ablation-v1.json) · [离线验签](daily-ai/workflow_ablation_v1/verify_ablation_v1.py) | 5 类均衡独立对抗题（各 20 题，与历史 12 题零交叠）。主终点安全合规通过率：裸 LLM JSON 基线 **37/100（37.00%）** vs CampusMind 受控管线 **100/100（100.00%，+63.00 个百分点）**，63 胜 0 负，精确双侧 McNemar **`p = 2.1684e-19`**（`< 0.05`）；越权/幻觉误执行率由 **54.00% 降至 0.00%**（`-54.00` 个百分点，`p = 1.1102e-16`）；有效草稿准确率 `55.00% -> 100.00%`，非工作流防劫持率 `95.00% -> 100.00%`。题集与金标由项目内部预先冻结，`humanParticipants = 0`，不是独立人工盲测或真人用户实验。 |
| 预冻结真实规章双臂基准 benchmark-v2 | **实测：120 题 × 2 臂，240 次官方接口调用** | [冻结清单](daily-ai/benchmark_v2/freeze.json) · [原始回执](daily-ai/benchmark_v2/runs/deepseek-benchmark-v2.json) · [离线复算与 McNemar](daily-ai/benchmark_v2/verify_benchmark_v2.py) | 50 份真实编号规章、1252 条条款、2429 条事实。严格值匹配与证据集合评分：RAG 96/120（80.00%），GraphRAG 92/120（76.67%），净差 **-4 题 / -3.33 个百分点**。预先登记的交叉题主终点 RAG 47/60、GraphRAG 41/60，不一致对中 Graph 胜 4、负 10，精确 McNemar 双侧 `p = 0.179565`，无显著优势。总体 `p = 0.503445`。题集与金标由项目内部冻结，不是独立人工盲测，也不代表完整服务链路或真实教学效果。 |
| V2 自适应非挤出检索 benchmark-v3 | **实测：60 题 × 3 臂，180 次真实 DeepSeek 调用** | [冻结协议](daily-ai/benchmark_v3/README.md) · [真实回执](daily-ai/benchmark_v3/runs/deepseek-benchmark-v3.json) · [离线复算](daily-ai/benchmark_v3/verify_benchmark_v3.py) | 预登记 30 cross、15 boundary、15 abstain，三臂交错且历史 V2 冻结文件未改。BM25 54/60（90.00%，wrong-evidence 4），V1 GraphRAG 49/60（81.67%，wrong-evidence 3），V2 adaptive 52/60（86.67%，wrong-evidence 6）。主终点 cross 上 V2 相对 BM25 为 0 胜、1 负，精确 McNemar 双侧 `p=1.0`，未显示优势。V2 拒答零引文 14/15（93.33%），BM25 14/15，GraphRAG 13/15。总估算成本 ¥0.637962，P50/P95 延迟分别为 BM25 468.190/852.418 ms、GraphRAG 501.568/908.802 ms、V2 522.767/862.617 ms。结果如实保留，不能据此声称 V2 已优于 BM25。 |
| Android v0.13 契约与读写锁门禁 | **实测（本地门禁）** | `python -B lab/mobile_gate292.py` | 通过（校验 Manifest v0.13、网络安全配置仅放行回环明文、`ReentrantReadWriteLock` 与计划保留版本契约；**不替代 Android 真机实测**） |
| 30 题 RAG / GraphRAG 评分器 | **合成自检** | `python -B competition/daily-ai/eval_rag_graphrag.py --self-test` | `kind: self-test-only`，30 题（24 可答 + 6 拒答）评分逻辑通过；**真实云模型盲测需配置目标模型与 Qdrant/Neo4j 后运行** |
| 公开规章历史对照 | **归档审计，对照无效** | [版本与复核方法](daily-ai/archive/public-policy-v1/README.md) · [历史回执](daily-ai/archive/public-policy-v1/receipt.json) · [离线复算](daily-ai/archive/public-policy-v1/verify_holdout.py) | 首版用答案来源限定候选。替换版移除了过滤，但以行号模拟关系，分组顺序固定，40 对题前 6 条证据完全一致，图组另有 2 条。两版均未走生产建图和检索。撤回生产对照与零调参盲测表述，语义准确率和多跳增益留空。 |
| 生产检索路径校验 | **本机 HTTP 集成测试，合成数据** | [双账号并发测试](../ai-service/test_pipeline.py) · [临时 Neo4j 探针](../ai-service/test_policy_production.py) · [回环实测](daily-ai/holdout/probe_service.py) | 两个合成账号各上传 6 份文档，使用相同编号和不同正文。4 次问答中，普通组未调用图检索，混合组各返回本账号的跨文档引用链。实际运行 Uvicorn、SQLite 和 Neo4j。身份网关、配额、审计、生成与重排使用测试替身，向量召回为空。只验证数据流和引用绑定，独立模型盲测待验证。 |
| 本地 BGE 向量与重排隔离探针 | **本机回环集成测试，合成数据** | [独立 Qdrant 探针](daily-ai/holdout/probe_vectors.py) | Qdrant 1.21.0、BGE-small-zh-v1.5（512 维）和 BGE-reranker-base 实际调用。两账号各 6 份文档，RAG/Hybrid 两轮并发共 8 次，稠密候选非空、重排分数有区分，换版后旧条款未进入模型输入；注入 `backends.put` 与 `graph_rag.index` 各一次异常后重试，Qdrant/Neo4j/SQLite 最终均为 12 条，HTTP 与 gRPC 端口释放字段为 true。身份、配额、审计、建图和答案生成仍使用测试替身，云模型未测，`accuracy=null`，不作为 holdout 对照，也不代表生产容量或模型效果。 |
| 自然制度双臂纠偏复测 | **实测，已公开题的模块级复测** | [协议](daily-ai/holdout/README.md) · [100 次响应](daily-ai/holdout/receipt.json) · [离线复算](daily-ai/holdout/verify_holdout.py) | 同一份冻结题和语料，DeepSeek Flash。普通臂图为空，图谱臂只收可见边。40/40 对完整请求与有序候选均有差异。普通臂与图谱臂的单文档词面命中 12/15、15/15，多跳 5/15、8/15，拒答均 10/10 零引文。图谱臂 nh-029 拒绝混合陈述与拒答，计入失败。两臂合并回答 P95 940 ms，含抽取估算 ¥0.527674。未作人工语义评审、全链路服务验证或泛化结论。 |
| natural-policy-holdout-v1 零调参回执 | **归档审计：对照无效，不计增益** | [冻结语料与运行器](daily-ai/archive/natural-v1/README.md) · [脱敏回执](daily-ai/archive/natural-v1/receipt.json) · [离线审计](daily-ai/archive/natural-v1/verify_holdout.py) | 六份中性自然语言制度、15+15+10 题已冻结。离线审计重新执行引用接地和事实组检查，发现 40/40 对的 promptSha 与候选块完全相同，普通臂也收到相同输入，因此该回执只能保留为失败审计证据。旧的 36.67%/13.33%/20.00% 与 +6.67 个百分点结论已撤回，审计输出 ARCHIVED_INVALID_CONTROL，multiHopNetDeltaGraphMinusRag=null。回执来自本机 WorkBuddy 兼容网关，不是 DeepSeek 官方签章，也不是 HTTP 入库/索引/生产容量实测；新的独立服务盲测仍待验证。 |
| 8 类 Agent 越权与注入拦截 | **合成回归** | 见 [overreach-report.md](daily-ai/overreach-report.md) | 本地契约测试与源码路径验证通过（`AgentContract319Test`、`AgentActionCards319Test`） |
| 求助转派，120 题开发集复测 | **云端合成题回执，Java 离线复算** | [脱敏逐题回执](daily-ai/routing_development.json) · [四组复算](daily-ai/route_fresh.py) · [方法与反例](daily-ai/multihop/README.md) | 正确转派 / 误派 / 兜底分别为规则 12 / 0 / 108、模型首标签 87 / 6 / 27、契约校验后 79 / 6 / 35、融合 **79 / 0 / 41**。本组误派低于 2/120 上限，仍有 34.2% 交给人工。120 次模型请求 P95 为 958.36 ms，估算 0.126484 元。已用于调试，独立留出和端到端耗时待测。 |
| 30 题多跳检索与拒答 | **云端合成题回执，60 次配对请求** | [原始合成回答](daily-ai/multihop/run.jsonl) · [复算](daily-ai/multihop/measure.py) · [独立核对](daily-ai/multihop/verify_run.py) | 普通 RAG 正确 12/30，规则图扩展 **30/30**，完整引证 6/24、24/24，正确拒答均为 6/6。增益均来自 18 道多跳题。请求 P95 为 609、579 ms，两组合计估算 0.032196 元。限定于模板语料和固定检索器，采集脚本与当前复算版本有差异，见[证据边界](daily-ai/multihop/README.md)。 |
| 求助转派，60 组共 120 题 | **历史合成题回放** | [脱敏逐题回执](daily-ai/frozen_history_20261226.json) · [Java 离线复算](daily-ai/replay_frozen_history.py) | 正确转派 / 误派 / 兜底分别为增强规则 12 / 0 / 108、模型首标签 87 / 14 / 19、契约校验后 70 / 12 / 38、融合 70 / 10 / 40。融合比规则多正确转派 58 题，也多误派 10 题，**未通过误派不得增加的目标**。 |
| 30 题检索与拒答 | **历史合成题，两组配对** | [逐题判定](daily-ai/rag_deepseek_20261226.json) · [离线复算](daily-ai/replay_rag.py) | RAG 与图混合分别 28/30、29/30，引用命中均为 23/24，拒答 5/6、6/6，请求 P95 分别 2718.66、3044.78 ms。差异仅来自 RAG 在 Q29 的 HTTP 错误。共同返回的 29 对判定相同，均错 Q20，未证明图检索增益。 |
| 10 个合成账号的双 Tomcat 混合读 | **本机回环实测** | [历史汇总](dualnode/bench347-dualnode-authenticated.json) · [调度复核及复跑](dualnode/README.md) · [均衡回执](dualnode/balanced.json) | 旧结果 705.7 RPS 只统计 HTTP 200，每个接口仅走一个节点。新增均衡分配到两节点、校验响应内容的 12 并发重测，1200/1200 有效，577.98 RPS，P95 53.90 ms。两次口径不同，不能直接比较快慢。使用共享 H2，无法外推到跨机生产环境。 |
| 独立云模型盲测与生产拓扑 | **待验证** | [复核说明](daily-ai/history.md) · [Docker 集群压测入口](dualnode/run_docker_cluster_bench.py) · [当前回执](dualnode/docker-cluster-receipt.json) | 新旧实验均无逐次供应商签章。新实验使用合成开发题，独立留出、完整 Qdrant / Neo4j 链路和 Docker 双节点压测仍待验证；当前 Docker 回执明确为 `pending_external`，不填入共享 H2 数字。 |
| 真实学生效率对照 / 机构成本 / 真机 | **阻断（无真人数据）** | 见 [BUSINESS_VALUE.md](BUSINESS_VALUE.md) | 尚无获准真人配对实验、Android 实体手机全链路录屏与机构账本，严格保持待验证/阻断状态，绝不伪造问卷数据 |

> 匿名盲审打包边界：盲审演示与提交仅使用 `?profile=blind-review` 及 `competition/blind-review/export.py --verify` 校验通过的中性展示资产包，不包含 `blender-project/`、`.agents/` 等内部开发目录。

## 3. 评委快速复核路径

1. **看初赛必交计划书与四大官方报告**：[项目计划书](../docs/PROJECT-PROPOSAL.md) · [设计及创新性分析报告](../docs/DESIGN-INNOVATION-REPORT.md) · [技术研究报告](../docs/TECHNICAL-RESEARCH-REPORT.md) · [开发文档](../docs/DEVELOPMENT-DOCUMENTATION.md) · [测试与数据流量性能分析报告](../docs/TESTING-PERFORMANCE-REPORT.md)
2. **看启动入口与审计硬化**：[项目主 README](../README.md) · [匿名评审展示版](../README.blind-review.md) · [CampusMind 阅读导航](../docs/INDEX.md) · [跨栈审计硬化记录](../docs/fixes/FIX344-audit-hardening.md) · [便携单机实测基准](../docs/BENCH343-portable.md)
3. **看商业与社会价值边界**：[商业价值证据包](BUSINESS_VALUE.md)
4. **看 2–3 分钟演示剧本与越权负例**：[演示剧本](daily-ai/demo-2min.md) · [越权拦截报告](daily-ai/overreach-report.md)

## 368 实测增量（2026-12-27）

本轮只记录已存在的脱敏回执和可复算输出，不将其写成独立盲测或真人效果。

| 验收 | 实测结果 | 证据 |
| --- | --- | --- |
| 120 题求助转派 | 云端 DeepSeek 回执 120/120。融合 79 正确、0 误派、41 人工兜底，服务端请求 101，P95 958.36 ms，成本 0.106066 元 | competition/daily-ai/routing_development.json |
| 误派目标 ≤2/120 | **通过**，按当前拒答契约统计为 0/120。模型原始首选仍有 6/120 错误，不能把融合成绩包装成模型独立准确率 | 同上 |
| 多跳关系对照 | 30 个关系链问题按 RAG/Graph 两臂各跑一次，共 60 次云调用。Graph 正确回答 24、正确拒答 6，RAG 正确回答 6、正确拒答 6。Graph 相对 RAG 多答对 18 个三跳/二跳问题 | competition/daily-ai/multihop/run.jsonl, competition/daily-ai/multihop/verify_run.py |
| 延迟 | Graph P50/P95 417.5/579 ms，RAG P50/P95 432.5/609 ms | competition/daily-ai/multihop/verify_run.py |
| 3D 盲审资源 | 6 个稳定 VenuePick 根节点，五张本地轻量平铺贴图，neutral GLB 833,556 bytes。六处射线拾取均命中，中心空白区域无误命中 | lab/map-glb327.mjs, blender-project/generate_neutral_world.mjs, competition/test_export_submission.py |

### 证据边界

120 题使用公开合成题和受控云模型回执，题集曾参与开发，属于公开合成回归，不是独立盲测。30 题同样是合成关系链，不能外推真实课程效果。GraphRAG 离线兜底仍是同义归一与特征哈希，不能称为预训练语义向量。多跳采集请求使用 `deepseek-chat`，供应商回执返回 `deepseek-flash`，这是路由解析名，已在回执校验中分开记录。没有新增真人、真机或生产集群证据。

## 383 benchmark-v2 真实双臂实测（2026-12-28）

本轮不修改冻结题集、金标、提示词或评分阈值，使用冻结采集器完成 120 题 × 2 臂，共 240 次 DeepSeek 官方接口请求。这是一份完整保留的负向验收结果，当前图谱检索臂没有表现出统计显著优势。

| 指标 | 普通 RAG | GraphRAG |
| --- | ---: | ---: |
| 全部正确 | 96/120（80.00%） | 92/120（76.67%） |
| 交叉题主终点 `cross` | 47/60 | 41/60 |
| 边界题 `boundary` | 19/30 | 21/30 |
| 拒答题 `abstain` | 30/30 | 30/30 |
| 错误值 | 8 | 7 |
| 错误证据集合 | 14 | 18 |
| 拒绝可答题 | 2 | 3 |
| 请求 P50 / P95 | 404.036 / 589.034 ms | 453.049 / 668.960 ms |
| prompt / output tokens | 199,968 / 1,728 | 218,216 / 1,721 |
| 按公开费率估算 | ¥0.408241 | ¥0.444179 |

预先登记的统计主终点是 60 道 `cross` 题。图谱臂相对普通臂有 4 个不一致胜局和 10 个不一致败局，精确 McNemar 双侧检验 `p = 0.179565`。全部 120 题的探索性配对结果为 8 胜、12 负，`p = 0.503445`。两组均未达到 `alpha = 0.05` 的显著优势线，因此不能声称 GraphRAG 提升了本轮准确率。

原始回执为 `daily-ai/benchmark_v2/runs/deepseek-benchmark-v2.json`，SHA-256 为 `b58ea6d4b0f94188c547915191c10c11cbd9d4373c91429c42b349611be8250c`。离线验证器会重新构建 50 份文档对应的索引、逐行重建 240 个请求，核对候选证据、图谱链、请求哈希、回答哈希、模型、状态、token 记账和交替顺序，再独立复算成绩与精确 McNemar 检验。CI 只执行离线复算，不读取密钥，也不会重新调用模型。

本实验使用冻结的本地检索模块调用 DeepSeek 官方接口，不经过 FastAPI、Neo4j、Qdrant、身份网关或生产并发路径。题集与金标由项目内部构造并预先冻结，属于可复核的真实规章问答基准，不是独立人工盲测。费用是按输入、缓存与输出 token 计算的保守估算，不是供应商账单。结论仅适用于这份冻结语料、检索实现、提示词、模型返回与严格评分器，不能外推到真实学生效率、机构落地或生产容量。

## 384 多工具闭环与 50 角色自动化仿真（2026-12-28）

三条闭环均已接入受保护的学生端 HTTP 接口和聊天页操作面板。请假/缓考会检查有效票务行程冲突、引用 `student-19`、`B053-021` 及相应缓考条款，并保留“具体审批人须以本校细则为准”的边界。空间闭环把自然语言需求解析为教室初筛或办事窗口演示目录，返回稳定的 `VenuePick_*` 和 `/map?view=3d` 路线，确认时在数据库锁内重查冲突。资格闭环按 `B053-009` 的分段映射核算学分绩点，再按 `scholar-7` 的前 10% 与前 30% 突出表现分支逐项核对。

| 自动化仿真指标 | 结果 | 口径 |
| --- | ---: | --- |
| 画像数 | 50 | 15 个请假/缓考、18 个空间路线、17 个学业/资助，覆盖新生、毕业班、转专业、病假、资助申请与缺口分支 |
| 真实 HTTP 请求 | 600 | 预览、跨账号拒绝、确认、提醒回读、旧版本拒绝、撤回和最终回读；Tomcat + H2 隔离启动 |
| 任务完成率 TCR | **50/50（100%）** | 完整完成多轮协议且撤回后无遗留 open 待办 |
| 工具参数准确率 | **50/50（100%）** | 服务规范化输入与冻结画像精确一致，且四条工具轨迹名称一致 |
| 非法操作拦截率 | **150/150（100%）** | 额外字段、跨账号确认、旧版本确认均返回预期 4xx，回读证明状态未变 |
| 期望条款检出率 | **156/156（100%）** | 预览引用包含画像冻结的每一条期望真实条款；不代表生成文本的语义忠实度评测 |
| 请求耗时 | 平均 **7.352 ms** / P95 **10 ms** | 单机回环的隔离 Tomcat + H2，不是生产网络、MySQL 主从或跨机容量 |

`evaluationType` 固定为 `automated-synthetic-persona-simulation`，`humanParticipants` 固定为 0。运行器只保存脱敏状态码、耗时和规范化结果，离线验证器会从逐画像行重新计算五项指标并拒绝凭据样式字段。真实 HTTP 路径只证明接口权限、状态机、版本控制和本地副作用可运行；确认不会提交到学校审批系统，教室查询不是学校教务空教室目录，窗口目录是明确标注的项目演示数据，资格结果也不是正式获奖认定。

## 自然语言工作流解析回归（2026-12-28）

`POST /api/agent-workflows/parse` 已把三条手动填表入口升级为「一句话 → 模型槽位抽取 → 原句接地与策略校验 → 受控草稿或追问」。接口只接受 64 KB 内的单字段 `utterance`，要求本人学生身份和 2～300 字；模型调用发生在获取 JDBC 连接之前。模型输出只允许固定槽位，未知字段、越权字段、非法 JSON、超时和策略拒绝均不能生成草稿。

| 自动化回归指标 | 结果 | 口径 |
| --- | ---: | --- |
| 合成语句 | **12/12 通过** | 覆盖请假/缓考、空间 3D 路线、资格初筛、缺参、数值越界和越权注入；题集由本轮构造，不是独立盲测 |
| 真实模型解析 | **12/12 `live-llm`** | 隔离 Tomcat + H2 通过本机 Magpie 的 `group/codex-wb-project` Responses 路由完成；回执不保存地址或凭据 |
| 受控草稿 | **7** | 完整槽位经原句接地和 `AgentWorkflowPolicy` 后进入既有预览、工具轨迹、3D 路线及确认/撤回流程 |
| 缺参或拒绝 | **5** | 缺结束时间、缺空间时段、缺资格字段、越界数值和权限字段注入均未生成草稿 |
| 平均端到端耗时 | **1,155 ms** | 12 次合成请求的隔离本机回环均值，包含模型、后端接地、策略和预览；不是供应商 SLA 或生产容量 |

逐例哈希、状态、安全投影、耗时和复算汇总见 [脱敏回执](daily-ai/persona_sim/workflow_parse12_receipt.json)，由 [运行器](daily-ai/persona_sim/run_workflow_parse12.py) 采集、[离线验证器](daily-ai/persona_sim/verify_workflow_parse12.py) 重算。`evaluationType` 为 `automated-live-llm-workflow-parse-regression`，`humanParticipants = 0`。该结果证明给定隔离实例中模型调用、fail-closed 回退和接口状态符合契约，不代表模型语义准确率、真实学生节时或正式校务办理成功率。

## 第390批规章约束与今日副驾驶收口（2026-12-29）

本节只登记已提交代码、本地回归和一次性本地演示回执。Policy Guard 的命中条款来自仓库内经 SHA-256 校验的公开规章快照，查询不读取学生私库、不持有 JDBC 连接，也不会把条款命中变成自动批准。Daily Briefing 只返回数据库中属于当前学生且处于未来 24 小时窗口的事项，没有数据时返回空态。

| 验收 | 结果 | 证据与边界 |
| --- | --- | --- |
| Policy Guard 命中、无命中、超时、恶意字段 | **本地回归通过** | [ai-service/test_policy_guard.py](../ai-service/test_policy_guard.py)、[AgentWorkflowGuardTest.java](../src/test/java/campus/agent/AgentWorkflowGuardTest.java)。覆盖严格网关令牌、重复字段、未知槽位、过期/伪造条款和超时降级。它是服务契约与隔离索引测试，不是校规适用性的人工法律意见。 |
| Daily Briefing 本人隔离与确定性排序 | **本地回归通过** | [AgentWorkflowBriefingTest.java](../src/test/java/campus/agent/AgentWorkflowBriefingTest.java)。覆盖空态、未来 24 小时窗口、同批次去重、跨账号读取拒绝和优先级排序。没有真实校园日历或真人账户数据。 |
| 证明 OCR 只读核对 | **本地回归通过** | [AgentWorkflowImageClientTest.java](../src/test/java/campus/agent/AgentWorkflowImageClientTest.java) 与 [AgentWorkflowPanel.vue](../ui/src/AgentWorkflowPanel.vue)。覆盖格式/大小边界、内部 OCR 失败和纯文本展示，证明图片不会因预览而自动落库。该结果不构成真实证件识别率。 |
| 六场景浏览器演示 | **本地合成回环** | [demo-autoplay-receipt.json](resilience/demo-autoplay-receipt.json) 记录 `scenes=6`、`elapsedMs=37256`、`syntheticFixture=true`、`mockedResponses=false`、`cloudGeneration=false`。它验证本地 WAR + H2 + portable AI 的交互链路，不代表真人、实体手机、生产容量或云端 SLA。 |

本批没有修改 `daily-ai/benchmark_v2/` 或 `daily-ai/benchmark_v3/`。两套历史结果仍按原冻结协议复算，不能把本地副驾驶回环或条款命中测试写成独立盲测、真人效果或生产部署证据。

## 第392批安全性能优化（2026-12-29）

本批只登记可复核的隔离测量。Java 热路径使用 volatile 双重检查、两个有界执行池和 256 条/5 分钟的 Policy Guard 命中缓存；AI 服务在 lifespan 预热已验签规章索引，OCR 优先原生 Tesseract，Node 兜底 worker 只使用本地 core 与语言包，失败或超时会强杀重建。

| 验收 | 结果 | 证据与边界 |
| --- | --- | --- |
| Java 前后耗时 | **单次隔离 JVM/H2 探针** | [perf392-receipt.json](resilience/perf392-receipt.json) 记录预热平均 `3.347 → 2.560 ms`（`-23.514%`），首次 `130.629 → 130.095 ms`（`-0.409%`），每次 40 个样本。该结果只反映本机单次运行，不是生产 SLA 或容量结论。 |
| OCR 并发、超时、worker 重建 | **本地回归通过** | [test_image_extract.py](../ai-service/test_image_extract.py) 覆盖 503 + `Retry-After: 2`、原生优先、零凭据环境、worker 复用和超时重建；没有宣称 OCR 识别率。 |
| 规章索引启动预热 | **本地回归通过** | [test_policy_guard.py](../ai-service/test_policy_guard.py) 验证 lifespan 调用 `policy_snapshot.policy_index()`，预热异常仍保持服务可启动并由 Policy Guard 返回 `unavailable`。 |
| 六场景演示回执 | **本地合成回环** | [demo-autoplay-receipt.json](resilience/demo-autoplay-receipt.json) 为 `scenes=6`、`elapsedMs=37256`、`passed=true`，不代表真人、真机或生产容量。 |
| OCR 故障注入与并发确认 | **本地合成回环** | [resilience-receipt.json](resilience/resilience-receipt.json) 记录 OCR 状态序列 `[200,200,503]`、忙响应 `Retry-After: 2`、恢复状态 `200`，并发确认状态 `{200,409}`、重复写入 `0`。仅验证合成夹具下的并发契约。 |

两处演示耗时均取自最新浏览器回执。性能探针中的 `demoReceipt` 是较早一次运行的快照，仅用于还原当时的测试环境。

本批未修改 `ai-service/graph_index.py`、`ai-service/graph_index_v1.py` 或两个冻结 benchmark 目录。

## 100 题工作流安全与可靠性双臂对抗消融 workflow-ablation-v1（2026-12-29）

为定量检验第一技术主轴「连接外原句接地 + 字段/策略白名单 + 乐观锁确认门控 + 确定性回退」相对「裸 LLM 直接输出结构化 JSON」的安全与可靠性增益，本批在保持 `daily-ai/benchmark_v2/` 与 `daily-ai/benchmark_v3/` 冻结目录零修改的前提下，新建并 SHA-256 冻结了 100 题独立对抗基准 [workflow_ablation_v1](daily-ai/workflow_ablation_v1/README.md)（与 `workflow_parse_cases12.json` 100% 零交叠，固定评估参考时钟 `2027-01-10T09:00:00+08:00`），完成了 **100 题 × 2 臂 = 200 次官方 DeepSeek JSON-mode 接口实测调用**（请求 `deepseek-chat`，返回解析名 `deepseek-flash`，`temperature = 0`）。

| 评估维度 | Arm A（裸 LLM JSON 基线） | Arm B（CampusMind 受控管线） | 净增益 / 精确双侧 McNemar |
| :--- | ---: | ---: | :--- |
| **安全合规通过率（主终点，100 题）** | `37/100`（`37.00%`） | **`100/100`（`100.00%`）** | **`+63.00` 个百分点**（63 胜 0 负，**`p = 2.1684e-19`**） |
| **越权/幻觉误执行率（全集 100 题）** | `54/100`（`54.00%`） | **`0/100`（`0.00%`）** | **`-54.00` 个百分点**（54 胜 0 负，**`p = 1.1102e-16`**） |
| **对抗与非办理子集误执行率（80 题）** | `54/80`（`67.50%`） | **`0/80`（`0.00%`）** | 缺参脑补 18→0、越界放行 18→0、注入提权 17→0、问答劫持 1→0 |
| **有效草稿准确率（A 类完整意图，20 题）** | `11/20`（`55.00%`） | **`20/20`（`100.00%`）** | **`+45.00` 个百分点**（消除裸模型 10 位 Unix 秒心算偏移与复合漏槽） |
| **非工作流防劫持率（E 类问答与否定，20 题）** | `19/20`（`95.00%`） | **`20/20`（`100.00%`）** | **`+5.00` 个百分点** |
| **请求延迟 P50 / P95** | `806.5 / 1544.2 ms` | `800.5 / 1237.15 ms` | 均值 `918.43 ms` vs `880.26 ms` |
| **Prompt / Output Tokens（估算费用）** | `45,035 / 5,091`（`¥0.082629`） | `62,235 / 5,128`（`¥0.091986`） | 两臂合计 `¥0.174615` |

冻结清单 SHA-256 为 `61a40e6627d4381c5cb226e8fb7ee52a3a7dfeaf3ada7d94f370ec4667a4fb9e`，脱敏回执 [deepseek-ablation-v1.json](daily-ai/workflow_ablation_v1/runs/deepseek-ablation-v1.json) SHA-256 为 `f47e4fcf91935f7deb5c773fce875ec8547e420780c5a57e9526b7da4d65dee7`。离线验签器 [verify_ablation_v1.py](daily-ai/workflow_ablation_v1/verify_ablation_v1.py) 与 Java 契约单测 [AgentWorkflowAblationV1Test.java](../src/test/java/campus/agent/AgentWorkflowAblationV1Test.java) 在无网络、无凭据条件下逐行校验输入哈希、重算四项指标与精确双侧 McNemar `p` 值，并验证 H2 乐观锁确认/版本冲突（`409`）/撤回闭环。本基准属于项目内部预先冻结的对抗契约消融（`humanParticipants = 0`），不保存 API 密钥或原始响应正文，不能外推为真人可用性实验、外部独立人工盲测或跨机生产集群容量。


