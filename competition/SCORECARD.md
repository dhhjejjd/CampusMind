# CampusMind 评委一页成绩单（Scorecard）

本页汇总 CampusMind 面向第二十届全国大学生软件创新大赛「AI 融入日常」赛题的可复核验证结果，严格区分 **实测（Measured）**、**合成/自检（Synthetic / Self-Test）** 与 **待验证（Pending）**，禁止将合成自检或估算结果外推为真实生产或真人用户成绩。

## 1. 当前核心能力与技术壁垒摘要

| 维度 | 核心落地实现 | 代码与证据入口 |
| :--- | :--- | :--- |
| **日常无感副驾驶** | 「今日副驾驶」自动聚合时间窗推荐、冲突预警、待确认席位与复习续读；受控 Action Card 动态推导 `requiresConfirmation` | `ui/src/TodayCopilot.vue`、`src/main/java/campus/AgentActionCards.java` |
| **可信执行与隐私安全** | 6 类动作白名单硬约束、ECDSA 设备挑战绑定（改密自动失效）、`anti-spoof-mn3` 活体检测、AES-256-GCM 加密保险库与 `fail-closed` 闭锁 | `src/main/java/campus/FaceDevice.java`、`ai-service/face.py`、`competition/daily-ai/overreach-report.md` |
| **端云协同与双路记忆** | 隐私优先端云路由与离线兜底；Neo4j 单事务原子 GraphRAG（`greedy_modularity_communities` 社区摘要 + IDF 加权排序） | `ai-service/graph_rag.py`、`ai-service/test_graph_rag_ranking.py` |
| **交互式 3D 数字孪生** | Three.js + GSAP + `.glb` 场馆模型资产、真 A* 路网步行导航、实时报名/预留口径统一与 WebGL 生命周期保护 | `ui/src/GeoScene.ts`、`ui/src/CampusMap.vue`、`ui/src/venueStats.ts` |
| **高并发分布式底座** | Spring Boot 3.3.13 + Redisson 分布式锁与跨实例共享限流 + MySQL 主从读写分离 + Memcached + RabbitMQ + Prometheus | `pom.xml`、`src/main/java/campus/CampusSecurity.java` |

## 2. 可复现验证记录（诚实分级）

| 验证项 | 类别 | 执行命令 | 当前结果与边界说明 |
| :--- | :---: | :--- | :--- |
| 盲审脱敏与凭据扫描 | **实测（本地）** | `python3 -B competition/blind-review/check.py` | 通过（`BLIND_REVIEW_CLEAN=8`），全后缀 fail-closed 扫描 8 项单测通过（`competition/test_blind_check.py`） |
| 文档导航与价值边界校验 | **实测（本地）** | `python3 -B lab/docs326.py` | 通过（检查所有本地链接有效性、5 类证据状态完整性与禁止夸大声明） |
| GraphRAG 边召回与社区排序 | **实测（单测）** | `python3 -B ai-service/test_graph_rag_ranking.py` | 通过（验证实体/关系精确匹配覆盖率与社区 IDF 加权排序） |
| RAG 引用核验与诚实拒答 | **实测（单测）** | `python3 -B ai-service/test_knowledge_citations.py` | 通过（验证标题感知重排、合法引用透传、越界/无依据拒收、证据不足诚实拒答） |
| 30 题 RAG / GraphRAG 评分器 | **合成自检** | `python3 -B competition/daily-ai/eval_rag_graphrag.py --self-test` | `kind: self-test-only`，30 题（24 可答 + 6 拒答）评分逻辑通过；**不代表真实云模型成绩** |
| 客观交互成本脚本校验 | **合成自检** | `node competition/daily-ai/path_cost_eval.cjs --self-test` | `kind: self-test-only`，验证 CSV/JSON 聚合逻辑；真实耗时需启动本地服务后加 `--base` 实测 |
| 8 类 Agent 越权与注入拦截 | **合成回归** | 见 `competition/daily-ai/overreach-report.md` | 本地契约测试与源码路径验证通过（`AgentContract319Test`、`AgentActionCards319Test`） |
| 云模型 30 题盲测 / 双节点压测 | **待验证** | `eval_rag_graphrag.py --base ...` / `lab/measure.py` | 需在目标硬件与已配置真实大模型/分布式拓扑环境运行后回填原始 JSON 与硬件配置 |
| 真实学生效率对照 / 机构成本 | **阻断（无真人数据）** | 见 `competition/BUSINESS_VALUE.md` | 无获准真人试点与机构账本，严格保留待验证/阻断状态，绝不伪造问卷数据 |

> 匿名盲审打包边界：盲审演示与提交仅使用 `?profile=blind-review` 及 `competition/blind-review/export.py` 导出的中性展示资产包，不包含含特定校区名称的探索性离线三维工程目录。

## 3. 评委快速复核路径

1. **看定位与 30 秒启动**：[项目主 README](../README.md) · [匿名评审展示版](../README.blind-review.md)
2. **看文档总索引**：[CampusMind 阅读导航](../docs/INDEX.md)
3. **看商业与社会价值边界**：[商业价值证据包](BUSINESS_VALUE.md)
4. **看 2–3 分钟演示剧本与越权负例**：[演示剧本](daily-ai/demo-2min.md) · [越权拦截报告](daily-ai/overreach-report.md)
