# CampusMind 评委一页成绩单（Scorecard）

本页汇总 CampusMind 面向第二十届全国大学生软件创新大赛「AI 融入日常」赛题的可复核验证结果，严格区分 **实测（Measured）**、**合成/自检（Synthetic / Self-Test）** 与 **待验证（Pending）**，禁止将合成自检或单机回环数据外推为真实生产集群容量或真人用户成绩。

## 1. 当前核心能力与技术壁垒摘要

| 维度 | 核心落地实现 | 代码与证据入口 |
| :--- | :--- | :--- |
| **日常无感副驾驶** | 「今日副驾驶」自动聚合时间窗推荐、冲突预警、待确认席位与复习续读；受控 Action Card 基于结构化工具意图与否定词约束动态推导 `requiresConfirmation` | [TodayCopilot.vue](../ui/src/TodayCopilot.vue)、[AgentActionCards.java](../src/main/java/campus/AgentActionCards.java) |
| **可信执行与跨栈安全** | `/api/**` 与 `/compat/**` 默认认证闭锁（仅显式开放登录引导与公开只读目录）、右起 CIDR 可信代理链防 `X-Forwarded-For` 伪造、6 类动作白名单、ECDSA 设备挑战绑定、`anti-spoof-mn3` 活体与 AES-256-GCM 保险库 | [CampusSecurity.java](../src/main/java/campus/CampusSecurity.java)、[FaceDevice.java](../src/main/java/campus/FaceDevice.java)、[FIX344 审计硬化](../docs/fixes/FIX344-audit-hardening.md) |
| **端云协同与接地 GraphRAG** | 身份接口默认首跳对齐 `http://gateway/api/auth/me` 并支持多节点有序故障转移、生命周期级异步 Redis 复用、SQLite WAL + 审计微批提交；流式问答采用分句核对来源并限制未经核验的正文输出；分布式回收站/恢复与实体归一化 GraphRAG（离线兜底使用字词特征哈希与别名匹配） | [app.py](../ai-service/app.py)、[knowledge.py](../ai-service/knowledge.py)、[graph_rag.py](../ai-service/graph_rag.py) |
| **交互式 3D 数字孪生** | Three.js + GSAP + Draco 压缩校园演示模型（`27.32 MB -> 2.29 MB`，缩减 `91.6%`）+ 本地 `DRACOLoader`、动态距离比例尺悬浮标签/瘦身光柱、建筑实体点击聚焦、真 A* 路网漫游与 WebGL 停帧恢复保护 | [GeoScene.ts](../ui/src/GeoScene.ts)、[CampusMap.vue](../ui/src/CampusMap.vue)、[3d-engine.md](../docs/3d-engine.md) |
| **双模式运行底座与移动并发** | **便携演示模式**（Tomcat 10.1.34 + Gzip + H2 单机一键启动）与 **分布式容器拓扑**（Spring Boot 3.3.13 + 事务外资格校验 + 请求内鉴权缓存/GET 读副本 + 毫秒令牌桶 Lua 原子 Redis 限流 + MySQL 主从 + RabbitMQ）；Android 端采用 `ReentrantReadWriteLock` 并发请求与端点分级超时 | [BookingController.java](../src/main/java/campus/BookingController.java)、[android/src/Api.java](../android/src/Api.java)、[http.ts](../ui/src/http.ts) |

## 2. 可复现验证记录（诚实分级）

| 验证项 | 类别 | 执行命令 | 当前结果与边界说明 |
| :--- | :---: | :--- | :--- |
| 跨栈架构与安全硬化守卫 | **实测（单测+门禁）** | `mvnw.cmd -B -Dtest=ArchitectureHardening344Test test` / `python -B lab/audit344.py` | 通过（Java 6 项 + AI 服务 17 项 + `httpDedup344.cjs` + `audit344.py` 全栈静态与行为回归通过，见 [FIX344](../docs/fixes/FIX344-audit-hardening.md)） |
| 便携单机 8 并发与 3D 载荷传输 | **实测（本机回环）** | 见 [BENCH343-portable.md](../docs/BENCH343-portable.md) | `/api/board` 8 并发 5s 达 `998.4 RPS`（HTTP 200 P50 `5.82 ms` / P95 `25.21 ms`，`0` 5xx）；`campus-world-v3.glb` `2,400,888 B` 回环中位 `17.0–30.5 ms`；**仅代表本机单节点回环，不代表多机生产容量** |
| 认证态浏览器 4 任务交互成本 | **实测（Playwright）** | `node competition/daily-ai/path_cost_eval.cjs --base http://127.0.0.1:18088` | 认证学生态 4 任务实测：路由跳转 `7 -> 4`（`-42.9%`）、交互点击 `12 -> 4`（`-66.7%`）、脚本耗时 `-45.6%`；**属自动化脚本路径对比，不代表真人用户节时结论** |
| 盲审脱敏扫描与中性资产导出 | **实测（本地）** | `python -B competition/blind-review/check.py` / `export.py --verify` | 通过（`BLIND_REVIEW_CLEAN=8`，`export.py --verify` 逐字节校验通过，8+5 项单测通过；默认扫描针对公开盲审清单，不替代整仓人工匿名审查） |
| 文档导航与价值边界校验 | **实测（本地）** | `python -B lab/docs326.py` | 通过（核验所有本地链接有效性、5 类证据状态完整性与禁止夸大声明） |
| GraphRAG 归一化排序与引用接地 | **实测（单测）** | `python -B -m unittest discover -s ai-service -p "test_*.py"` | 通过（覆盖容错三元组解析、实体归一化、社区 IDF+二元组排序、词法接地核验、流式零未验证正文泄露与诚实拒答） |
| Android v0.13 契约与读写锁门禁 | **实测（本地门禁）** | `python -B lab/mobile_gate292.py` | 通过（校验 Manifest v0.13、网络安全配置仅放行回环明文、`ReentrantReadWriteLock` 与计划保留版本契约；**不替代 Android 真机实测**） |
| 30 题 RAG / GraphRAG 评分器 | **合成自检** | `python -B competition/daily-ai/eval_rag_graphrag.py --self-test` | `kind: self-test-only`，30 题（24 可答 + 6 拒答）评分逻辑通过；**真实云模型盲测需配置目标模型与 Qdrant/Neo4j 后运行** |
| 8 类 Agent 越权与注入拦截 | **合成回归** | 见 [overreach-report.md](daily-ai/overreach-report.md) | 本地契约测试与源码路径验证通过（`AgentContract319Test`、`AgentActionCards319Test`） |
| 求助转派，60 组共 120 题 | **历史合成题回放** | [脱敏逐题回执](daily-ai/frozen_history_20261226.json) · [Java 离线复算](daily-ai/replay_frozen_history.py) | 正确转派 / 误派 / 兜底分别为增强规则 12 / 0 / 108、模型首标签 87 / 14 / 19、契约校验后 70 / 12 / 38、融合 70 / 10 / 40。融合比规则多正确转派 58 题，也多误派 10 题，**未通过误派不得增加的目标**。 |
| 30 题检索与拒答 | **历史合成题，两组配对** | [逐题判定](daily-ai/rag_deepseek_20261226.json) · [离线复算](daily-ai/replay_rag.py) | RAG 与图混合分别 28/30、29/30，引用命中均为 23/24，拒答 5/6、6/6，请求 P95 分别 2718.66、3044.78 ms。差异仅来自 RAG 在 Q29 的 HTTP 错误。共同返回的 29 对判定相同，均错 Q20，未证明图检索增益。 |
| 10 个合成账号的双 Tomcat 混合读 | **本机回环实测** | [历史汇总](dualnode/bench347-dualnode-authenticated.json) · [调度复核及复跑](dualnode/README.md) · [均衡回执](dualnode/balanced.json) | 旧结果 705.7 RPS 只统计 HTTP 200，每个接口仅走一个节点。新增均衡分配到两节点、校验响应内容的 12 并发重测，1200/1200 有效，577.98 RPS，P95 53.90 ms。两次口径不同，不能直接比较快慢。使用共享 H2，无法外推到跨机生产环境。 |
| 独立云模型盲测与生产拓扑 | **待验证** | [复核说明](daily-ai/history.md) | 未保留逐次供应商证明。独立留出、完整 Qdrant / Neo4j 链路和 Docker 双节点压测仍待验证。 |
| 真实学生效率对照 / 机构成本 / 真机 | **阻断（无真人数据）** | 见 [BUSINESS_VALUE.md](BUSINESS_VALUE.md) | 尚无获准真人配对实验、Android 实体手机全链路录屏与机构账本，严格保持待验证/阻断状态，绝不伪造问卷数据 |

> 匿名盲审打包边界：盲审演示与提交仅使用 `?profile=blind-review` 及 `competition/blind-review/export.py --verify` 校验通过的中性展示资产包，不包含 `blender-project/`、`.agents/` 等内部开发目录。

## 3. 评委快速复核路径

1. **看初赛必交计划书与四大官方报告**：[项目计划书](../docs/PROJECT-PROPOSAL.md) · [设计及创新性分析报告](../docs/DESIGN-INNOVATION-REPORT.md) · [技术研究报告](../docs/TECHNICAL-RESEARCH-REPORT.md) · [开发文档](../docs/DEVELOPMENT-DOCUMENTATION.md) · [测试与数据流量性能分析报告](../docs/TESTING-PERFORMANCE-REPORT.md)
2. **看启动入口与审计硬化**：[项目主 README](../README.md) · [匿名评审展示版](../README.blind-review.md) · [CampusMind 阅读导航](../docs/INDEX.md) · [跨栈审计硬化记录](../docs/fixes/FIX344-audit-hardening.md) · [便携单机实测基准](../docs/BENCH343-portable.md)
3. **看商业与社会价值边界**：[商业价值证据包](BUSINESS_VALUE.md)
4. **看 2–3 分钟演示剧本与越权负例**：[演示剧本](daily-ai/demo-2min.md) · [越权拦截报告](daily-ai/overreach-report.md)
